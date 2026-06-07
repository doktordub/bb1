from __future__ import annotations

import asyncio
import unittest

from backend.agent.capability_cache import CapabilityCache
from backend.agent.mcp_gateway import McpGateway, McpGatewayError
from backend.configuration import McpConfig
from backend.models.domain import HealthState, McpCapability


class _FakeFunction:
    def __init__(self, name: str, description: str, parameters: dict[str, object]) -> None:
        self.name = name
        self.description = description
        self._parameters = parameters

    def parameters(self) -> dict[str, object]:
        return dict(self._parameters)


class _FakeMcpTool:
    def __init__(self, *, functions: list[_FakeFunction], **kwargs: object) -> None:
        self.functions = functions
        self.kwargs = kwargs
        self.is_connected = False
        self.close_calls = 0

    async def __aenter__(self) -> "_FakeMcpTool":
        self.is_connected = True
        return self

    async def close(self) -> None:
        self.close_calls += 1
        self.is_connected = False


class _FailingMcpTool(_FakeMcpTool):
    async def __aenter__(self) -> "_FailingMcpTool":
        raise RuntimeError("connection refused")


class McpGatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = McpConfig(
            url="http://127.0.0.1:9000/mcp",
            request_timeout_seconds=7,
            tool_name_prefix="bb1",
            allowed_tools=["weather"],
            approval_mode="never_require",
        )

    def test_startup_caches_normalized_capabilities(self) -> None:
        capability_cache = CapabilityCache()
        created_tools: list[_FakeMcpTool] = []

        def tool_factory(**kwargs: object) -> _FakeMcpTool:
            tool = _FakeMcpTool(
                functions=[
                    _FakeFunction(
                        name="bb1_weather",
                        description="Look up the weather.",
                        parameters={
                            "type": "object",
                            "properties": {
                                "city": {"type": "string", "description": "City name"}
                            },
                            "required": ["city"],
                            "additionalProperties": False,
                        },
                    )
                ],
                **kwargs,
            )
            created_tools.append(tool)
            return tool

        gateway = McpGateway(self.config, capability_cache, tool_factory=tool_factory)

        health = asyncio.run(gateway.startup())
        self.addCleanup(lambda: asyncio.run(gateway.aclose()))

        self.assertEqual(health.state, HealthState.READY)
        self.assertIn("1 cached capability", health.detail)
        self.assertEqual(capability_cache.count, 1)
        self.assertEqual(len(created_tools), 1)
        self.assertEqual(created_tools[0].kwargs["name"], "bb1-backend-mcp")
        self.assertEqual(created_tools[0].kwargs["tool_name_prefix"], "bb1")
        self.assertEqual(created_tools[0].kwargs["request_timeout"], 7)
        self.assertEqual(created_tools[0].kwargs["approval_mode"], "never_require")
        self.assertEqual(created_tools[0].kwargs["allowed_tools"], ["weather"])
        self.assertFalse(created_tools[0].kwargs["load_prompts"])

        snapshot = capability_cache.snapshot()
        self.assertEqual(
            snapshot,
            [
                McpCapability(
                    name="bb1_weather",
                    description="Look up the weather.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "city": {"type": "string", "description": "City name"}
                        },
                        "required": ["city"],
                    },
                )
            ],
        )

    def test_startup_failure_preserves_existing_cache(self) -> None:
        capability_cache = CapabilityCache()
        capability_cache.replace(
            [
                McpCapability(
                    name="bb1_cached",
                    description="Already discovered.",
                    parameters={},
                )
            ]
        )

        gateway = McpGateway(
            self.config,
            capability_cache,
            tool_factory=lambda **kwargs: _FailingMcpTool(functions=[], **kwargs),
        )

        with self.assertRaises(McpGatewayError) as raised_error:
            asyncio.run(gateway.startup())

        self.assertIn("connection refused", str(raised_error.exception))
        self.assertEqual(
            capability_cache.snapshot(),
            [
                McpCapability(
                    name="bb1_cached",
                    description="Already discovered.",
                    parameters={},
                )
            ],
        )