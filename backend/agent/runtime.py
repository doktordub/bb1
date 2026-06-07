from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from agent_framework import Agent, AgentResponse, AgentResponseUpdate, ContextWindowCompactionStrategy, InMemoryHistoryProvider
from openai import AsyncOpenAI

from backend.agent.context_store import ContextStore, utc_now
from backend.agent.llm_client import build_llm_client
from backend.agent.session_registry import SessionRegistry
from backend.configuration import AppConfig, LlmConfig


class RuntimeUnavailableError(RuntimeError):
    pass


UpdateCallback = Callable[[AgentResponseUpdate], Awaitable[None]]


def build_history_provider() -> InMemoryHistoryProvider:
    return InMemoryHistoryProvider(
        load_messages=True,
        store_inputs=True,
        store_outputs=True,
        store_context_messages=False,
        skip_excluded=True,
    )


def build_compaction_strategy(llm_config: LlmConfig) -> ContextWindowCompactionStrategy:
    return ContextWindowCompactionStrategy(
        max_context_window_tokens=llm_config.max_context_window_tokens,
        max_output_tokens=llm_config.max_output_tokens,
        tool_eviction_threshold=llm_config.tool_eviction_threshold,
        truncation_threshold=llm_config.truncation_threshold,
        keep_last_tool_call_groups=llm_config.keep_last_tool_call_groups,
    )


def resolve_instruction_path(config_path: Path, instruction_file: str) -> Path:
    instruction_path = Path(instruction_file)
    if instruction_path.is_absolute():
        return instruction_path

    config_dir = config_path.resolve().parent
    repo_root = config_dir.parent
    candidates = [repo_root / instruction_path, config_dir / instruction_path]

    for candidate in candidates:
        if candidate.exists():
            return candidate

    return candidates[0]


def load_system_instructions(config_path: Path, instruction_file: str) -> tuple[Path, str]:
    instruction_path = resolve_instruction_path(config_path, instruction_file)
    instructions = instruction_path.read_text(encoding="utf-8").strip()
    if not instructions:
        raise ValueError(f"Instruction file '{instruction_path}' is empty.")
    return instruction_path, instructions


@dataclass(slots=True)
class AgentRuntime:
    agent: Agent
    session_registry: SessionRegistry
    context_store: ContextStore
    history_provider: InMemoryHistoryProvider
    compaction_strategy: ContextWindowCompactionStrategy
    instructions_path: Path
    instructions: str
    client: Any
    async_client: AsyncOpenAI | None = None
    mcp_tool: Any | None = None

    def configure_mcp_tool(self, mcp_tool: Any | None) -> None:
        self.mcp_tool = mcp_tool
        self.agent.mcp_tools = [] if mcp_tool is None else [mcp_tool]

    async def stream_turn(
        self,
        request_id: str,
        message: str,
        on_update: UpdateCallback | None = None,
    ) -> AgentResponse[Any]:
        response_stream = self.agent.run(
            message,
            stream=True,
            session=self.session_registry.session,
        )
        tool_names_by_call_id: dict[str, str] = {}

        async for update in response_stream:
            self._record_stream_update(request_id, update, tool_names_by_call_id)
            if on_update is not None:
                await on_update(update)

        return await response_stream.get_final_response()

    async def run_turn(self, request_id: str, message: str) -> None:
        response = await self.agent.run(
            message,
            session=self.session_registry.session,
        )
        assistant_text = response.text.strip()
        if not assistant_text:
            raise RuntimeError("Agent returned an empty assistant response.")

        self.context_store.append_assistant_message(
            assistant_text,
            timestamp=utc_now(),
        )

    async def aclose(self) -> None:
        if self.async_client is not None:
            await self.async_client.close()

    def _record_stream_update(
        self,
        request_id: str,
        update: AgentResponseUpdate,
        tool_names_by_call_id: dict[str, str],
    ) -> None:
        if update.text:
            try:
                self.context_store.append_partial_output(request_id, update.text)
            except KeyError:
                pass

        occurred_at = _coerce_datetime(update.created_at)
        for content in update.contents:
            if content.type == "mcp_server_tool_call":
                tool_name = _normalize_tool_name(content.tool_name)
                if content.call_id:
                    tool_names_by_call_id[content.call_id] = tool_name
                content.tool_name = tool_name
                try:
                    self.context_store.add_tool_activity(
                        request_id,
                        tool_name=tool_name,
                        phase="started",
                        occurred_at=occurred_at,
                    )
                except KeyError:
                    pass
            elif content.type == "mcp_server_tool_result":
                tool_name = tool_names_by_call_id.get(
                    content.call_id or "",
                    _normalize_tool_name(content.tool_name),
                )
                content.tool_name = tool_name
                try:
                    self.context_store.add_tool_activity(
                        request_id,
                        tool_name=tool_name,
                        phase="completed",
                        occurred_at=occurred_at,
                    )
                except KeyError:
                    pass


def _coerce_datetime(value: object) -> datetime | None:
    return value if isinstance(value, datetime) else None


def _normalize_tool_name(tool_name: str | None) -> str:
    normalized = (tool_name or "").strip()
    return normalized or "unknown"


def build_agent_runtime(
    config: AppConfig,
    config_path: Path,
    session_registry: SessionRegistry,
    context_store: ContextStore,
    *,
    client: Any | None = None,
) -> AgentRuntime:
    instructions_path, instructions = load_system_instructions(
        config_path,
        config.agent.instruction_file,
    )

    async_client: AsyncOpenAI | None = None
    resolved_client = client
    if resolved_client is None:
        llm_resources = build_llm_client(config.llm)
        resolved_client = llm_resources.client
        async_client = llm_resources.async_client

    history_provider = build_history_provider()
    compaction_strategy = build_compaction_strategy(config.llm)
    agent = Agent(
        client=resolved_client,
        name=config.agent.name,
        instructions=instructions,
        context_providers=[history_provider],
        compaction_strategy=compaction_strategy,
        default_options={
            "temperature": config.llm.temperature,
            "max_tokens": config.llm.max_output_tokens,
        },
    )

    return AgentRuntime(
        agent=agent,
        session_registry=session_registry,
        context_store=context_store,
        history_provider=history_provider,
        compaction_strategy=compaction_strategy,
        instructions_path=instructions_path,
        instructions=instructions,
        client=resolved_client,
        async_client=async_client,
        mcp_tool=None,
    )