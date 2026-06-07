from __future__ import annotations

from collections.abc import Callable
import logging
from typing import Any

from agent_framework import MCPStreamableHTTPTool

from backend.agent.capability_cache import CapabilityCache
from backend.configuration import McpConfig
from backend.models.domain import ComponentHealth, HealthState, McpCapability

logger = logging.getLogger(__name__)

BACKEND_MCP_CONNECTION_NAME = "bb1-backend-mcp"


class McpGatewayError(RuntimeError):
    pass


class McpGateway:
    def __init__(
        self,
        config: McpConfig,
        capability_cache: CapabilityCache,
        *,
        tool_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._config = config
        self._capability_cache = capability_cache
        self._tool_factory = tool_factory or MCPStreamableHTTPTool
        self._tool: Any | None = None

    @property
    def tool(self) -> Any | None:
        return self._tool

    async def startup(self) -> ComponentHealth:
        if self._tool is not None and getattr(self._tool, "is_connected", False):
            return self._ready_health(self._capability_cache.count)

        tool = self._build_tool()

        try:
            await tool.__aenter__()
        except Exception as exc:
            await self._safe_close(tool)
            raise McpGatewayError(
                f"MCP capability discovery failed for '{self._config.url}': {exc}"
            ) from exc

        self._tool = tool
        capabilities = self._normalize_capabilities(getattr(tool, "functions", []))
        self._capability_cache.replace(capabilities)
        return self._ready_health(len(capabilities))

    async def aclose(self) -> None:
        if self._tool is None:
            return

        tool = self._tool
        self._tool = None
        await self._safe_close(tool)

    def _build_tool(self) -> Any:
        return self._tool_factory(
            name=BACKEND_MCP_CONNECTION_NAME,
            url=self._config.url,
            tool_name_prefix=self._config.tool_name_prefix or None,
            request_timeout=self._config.request_timeout_seconds,
            approval_mode=self._config.approval_mode,
            allowed_tools=self._config.allowed_tools or None,
            load_prompts=False,
            description="BB1 backend MCP gateway",
        )

    def _normalize_capabilities(self, functions: list[Any]) -> list[McpCapability]:
        capabilities: list[McpCapability] = []

        for function in functions:
            name = getattr(function, "name", "")
            if not isinstance(name, str) or not name:
                continue

            description = getattr(function, "description", "")
            if not isinstance(description, str):
                description = ""

            parameters: dict[str, Any] = {}
            raw_parameters = getattr(function, "parameters", None)
            if callable(raw_parameters):
                resolved_parameters = raw_parameters()
                if isinstance(resolved_parameters, dict):
                    parameters = self._select_schema_metadata(resolved_parameters)

            capabilities.append(
                McpCapability(
                    name=name,
                    description=description,
                    parameters=parameters,
                )
            )

        return capabilities

    def _ready_health(self, capability_count: int) -> ComponentHealth:
        capability_label = "capability" if capability_count == 1 else "capabilities"
        return ComponentHealth(
            state=HealthState.READY,
            detail=(
                f"MCP capability discovery succeeded from '{self._config.url}' "
                f"with {capability_count} cached {capability_label}."
            ),
        )

    @staticmethod
    def _select_schema_metadata(schema: dict[str, Any]) -> dict[str, Any]:
        metadata: dict[str, Any] = {}

        schema_type = schema.get("type")
        if isinstance(schema_type, str):
            metadata["type"] = schema_type

        properties = schema.get("properties")
        if isinstance(properties, dict):
            metadata["properties"] = properties

        required = schema.get("required")
        if isinstance(required, list):
            metadata["required"] = [item for item in required if isinstance(item, str)]

        return metadata

    @staticmethod
    async def _safe_close(tool: Any) -> None:
        close = getattr(tool, "close", None)
        if not callable(close):
            return

        try:
            await close()
        except Exception:
            logger.exception("Failed to close the MCP tool during cleanup.")