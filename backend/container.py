from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
import logging
from pathlib import Path
from typing import Any

from agent_framework import AgentResponse, AgentResponseUpdate
from fastapi import Request

from backend.agent.capability_cache import CapabilityCache
from backend.agent.context_store import ContextStore
from backend.agent.health import build_initial_mcp_health, build_runtime_status
from backend.agent.mcp_gateway import McpGateway, McpGatewayError
from backend.agent.update_mapper import (
    build_complete_event,
    build_error_event,
    build_update_events,
)
from backend.agent.runtime import AgentRuntime, RuntimeUnavailableError, build_agent_runtime
from backend.agent.session_registry import SessionRegistry
from backend.configuration import AppConfig
from backend.models.domain import ComponentHealth, HealthState, RuntimeStatus
from backend.observability import build_log_context, emit_log, format_log_context
from backend.stream.broker import StreamBroker

UpdateCallback = Callable[[AgentResponseUpdate], Awaitable[None]]
StreamingTurnHandler = Callable[[str, str, UpdateCallback], Awaitable[AgentResponse[Any]]]
McpGatewayFactory = Callable[[AppConfig, CapabilityCache], McpGateway]

logger = logging.getLogger(__name__)


def _build_unavailable_turn_handler(detail: str) -> StreamingTurnHandler:
    async def _unavailable_turn_handler(
        request_id: str,
        message: str,
        on_update: UpdateCallback,
    ) -> AgentResponse[Any]:
        raise RuntimeUnavailableError(detail)

    return _unavailable_turn_handler


@dataclass(slots=True)
class AppContainer:
    config: AppConfig
    config_path: Path
    status: RuntimeStatus
    context_store: ContextStore
    session_registry: SessionRegistry
    capability_cache: CapabilityCache
    mcp_gateway: McpGateway
    stream_broker: StreamBroker
    runtime: AgentRuntime | None = None
    stream_turn_handler: StreamingTurnHandler = field(
        default_factory=lambda: _build_unavailable_turn_handler(
            "LLM runtime is not ready.",
        )
    )
    background_tasks: set[asyncio.Task[None]] = field(default_factory=set)

    def log_context(
        self,
        *,
        route: str | None = None,
        request_id: str | None = None,
        tool_name: str | None = None,
        **fields: Any,
    ) -> dict[str, Any]:
        return build_log_context(
            self.config,
            session_id=self.session_registry.session.session_id,
            route=route,
            request_id=request_id,
            tool_name=tool_name,
            **fields,
        )

    def start_turn(self, request_id: str, message: str) -> None:
        self.stream_broker.register_request(request_id)
        task = asyncio.create_task(
            self._run_turn(request_id, message),
            name=f"chat-turn-{request_id}",
        )
        self.background_tasks.add(task)
        task.add_done_callback(self.background_tasks.discard)

    async def _run_turn(self, request_id: str, message: str) -> None:
        started_at = asyncio.get_running_loop().time()
        emit_log(
            logger,
            logging.INFO,
            "Chat turn execution started.",
            **self.log_context(route="chat_turn", request_id=request_id),
        )

        try:
            final_response = await self.stream_turn_handler(
                request_id,
                message,
                lambda update: self._publish_update_events(request_id, update),
            )
            assistant_text = final_response.text.strip()
            if not assistant_text:
                raise RuntimeError("Agent returned an empty assistant response.")

            self.context_store.append_assistant_message(
                assistant_text,
                timestamp=_coerce_datetime(final_response.created_at),
            )
            self.context_store.mark_turn_completed(request_id)
            await self.stream_broker.publish(
                build_complete_event(
                    request_id,
                    final_response,
                    timestamp=_coerce_datetime(final_response.created_at),
                )
            )
            emit_log(
                logger,
                logging.INFO,
                "Chat turn completed.",
                **self.log_context(
                    route="chat_turn",
                    request_id=request_id,
                    duration_ms=_elapsed_milliseconds(started_at),
                    output_chars=len(assistant_text),
                ),
            )
        except asyncio.CancelledError:
            detail = "Chat turn was cancelled during shutdown."
            self.context_store.mark_turn_failed(request_id, detail)
            await self.stream_broker.publish(build_error_event(request_id, detail))
            emit_log(
                logger,
                logging.WARNING,
                "Chat turn cancelled.",
                **self.log_context(
                    route="chat_turn",
                    request_id=request_id,
                    duration_ms=_elapsed_milliseconds(started_at),
                    detail=detail,
                ),
            )
            raise
        except Exception as exc:
            detail = str(exc) or "Chat turn failed."
            self.context_store.mark_turn_failed(request_id, detail)
            await self.stream_broker.publish(build_error_event(request_id, detail))
            log_context = self.log_context(
                route="chat_turn",
                request_id=request_id,
                duration_ms=_elapsed_milliseconds(started_at),
                detail=detail,
            )
            if isinstance(exc, RuntimeUnavailableError):
                emit_log(logger, logging.ERROR, "Chat turn failed.", **log_context)
            else:
                logger.exception(
                    "Chat turn failed. | %s",
                    format_log_context(log_context),
                )
        finally:
            if self.session_registry.active_request_id == request_id:
                self.session_registry.end_turn(request_id)

    async def _publish_update_events(
        self,
        request_id: str,
        update: AgentResponseUpdate,
    ) -> None:
        for event in build_update_events(
            request_id,
            update,
            timestamp=_coerce_datetime(update.created_at),
        ):
            await self.stream_broker.publish(event)
            if event.get("event") == "tool_status":
                data = event.get("data", {})
                if isinstance(data, dict):
                    emit_log(
                        logger,
                        logging.INFO,
                        "Published tool status update.",
                        **self.log_context(
                            route="chat_turn",
                            request_id=request_id,
                            tool_name=_as_string(data.get("tool_name")),
                            phase=_as_string(data.get("phase")),
                        ),
                    )

    async def initialize_mcp(self) -> None:
        if self.runtime is not None:
            self.runtime.configure_mcp_tool(None)

        try:
            mcp_health = await self.mcp_gateway.startup()
        except McpGatewayError as exc:
            emit_log(
                logger,
                logging.WARNING,
                "MCP startup degraded.",
                **self.log_context(route="startup", detail=str(exc)),
            )
            mcp_health = ComponentHealth(
                state=HealthState.DEGRADED,
                detail=str(exc),
            )
        else:
            if self.runtime is not None and self.mcp_gateway.tool is not None:
                self.runtime.configure_mcp_tool(self.mcp_gateway.tool)
            emit_log(
                logger,
                logging.INFO,
                "MCP startup completed.",
                **self.log_context(
                    route="startup",
                    mcp_state=mcp_health.state.value,
                    capability_count=self.capability_cache.count,
                ),
            )

        self.status = build_runtime_status(
            self.config,
            llm_health=self.status.llm,
            mcp_health=mcp_health,
        )

    async def aclose(self) -> None:
        try:
            emit_log(
                logger,
                logging.INFO,
                "Closing backend runtime resources.",
                **self.log_context(route="shutdown"),
            )
            if self.background_tasks:
                for task in tuple(self.background_tasks):
                    task.cancel()
                await asyncio.gather(*tuple(self.background_tasks), return_exceptions=True)
            if self.runtime is not None:
                await self.runtime.aclose()
        finally:
            self.stream_broker.clear()
            await self.mcp_gateway.aclose()

    def reset_conversation(self) -> int:
        cleared_messages = self.context_store.visible_message_count
        self.session_registry.reset()
        self.context_store.clear()
        self.stream_broker.clear()
        return cleared_messages


def build_mcp_gateway(config: AppConfig, capability_cache: CapabilityCache) -> McpGateway:
    return McpGateway(config.mcp, capability_cache)


def build_container(
    config: AppConfig,
    config_path: Path,
    *,
    mcp_gateway_factory: McpGatewayFactory | None = None,
) -> AppContainer:
    context_store = ContextStore(
        max_visible_messages=config.context.max_visible_messages,
    )
    session_registry = SessionRegistry(
        reject_overlapping_requests=config.context.reject_overlapping_requests,
    )
    capability_cache = CapabilityCache()
    resolved_mcp_gateway_factory = mcp_gateway_factory or build_mcp_gateway
    mcp_gateway = resolved_mcp_gateway_factory(config, capability_cache)
    stream_broker = StreamBroker()

    runtime: AgentRuntime | None = None
    llm_health = ComponentHealth(
        state=HealthState.NOT_READY,
        detail="LLM runtime has not been initialized.",
    )
    stream_turn_handler = _build_unavailable_turn_handler(
        "LLM runtime is not ready.",
    )

    try:
        runtime = build_agent_runtime(
            config,
            config_path,
            session_registry,
            context_store,
        )
    except Exception as exc:
        llm_health = ComponentHealth(
            state=HealthState.NOT_READY,
            detail=f"LLM runtime initialization failed: {exc}",
        )
        stream_turn_handler = _build_unavailable_turn_handler(llm_health.detail)
        logger.exception(
            "Failed to initialize the Phase 3 LLM runtime. | %s",
            format_log_context(
                build_log_context(
                    config,
                    route="startup",
                    detail=llm_health.detail,
                )
            ),
        )
    else:
        llm_health = ComponentHealth(
            state=HealthState.READY,
            detail=(
                f"OpenAI chat completion runtime initialized for model '{config.llm.model}'."
            ),
        )
        stream_turn_handler = runtime.stream_turn
        emit_log(
            logger,
            logging.INFO,
            "LLM runtime initialized.",
            **build_log_context(
                config,
                route="startup",
                llm_state=llm_health.state.value,
            ),
        )

    return AppContainer(
        config=config,
        config_path=config_path,
        status=build_runtime_status(
            config,
            llm_health=llm_health,
            mcp_health=build_initial_mcp_health(),
        ),
        context_store=context_store,
        session_registry=session_registry,
        capability_cache=capability_cache,
        mcp_gateway=mcp_gateway,
        stream_broker=stream_broker,
        runtime=runtime,
        stream_turn_handler=stream_turn_handler,
    )


def get_container(request: Request) -> AppContainer:
    container = getattr(request.app.state, "container", None)
    if container is None:
        raise RuntimeError("Application container is not initialized.")

    return container


def _coerce_datetime(value: object) -> datetime | None:
    return value if isinstance(value, datetime) else None


def _elapsed_milliseconds(started_at: float) -> int:
    current_time = asyncio.get_running_loop().time()
    return int((current_time - started_at) * 1000)


def _as_string(value: object) -> str | None:
    return value if isinstance(value, str) else None
