from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from backend.agent.capability_cache import CapabilityCache
from backend.app import create_app
from backend.configuration import AppConfig
from backend.container import build_container
from backend.models.domain import ComponentHealth, HealthState


class _StubMcpGateway:
    def __init__(self, capability_cache: CapabilityCache) -> None:
        self.capability_cache = capability_cache
        self.tool = None

    async def startup(self) -> ComponentHealth:
        return ComponentHealth(
            state=HealthState.DEGRADED,
            detail="MCP discovery is stubbed for context route tests.",
        )

    async def aclose(self) -> None:
        return None


def _build_test_app():
    def container_factory(config: AppConfig, config_path):
        return build_container(
            config,
            config_path,
            mcp_gateway_factory=lambda _config, capability_cache: _StubMcpGateway(capability_cache),
        )

    return create_app(container_factory=container_factory)


class ContextRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client_context = TestClient(_build_test_app())
        self.client = self.client_context.__enter__()
        self.addCleanup(self.client_context.__exit__, None, None, None)
        self.container = self.client.app.state.container

    def test_get_context_returns_visible_messages_only(self) -> None:
        self.container.context_store.append_user_message("hello")
        self.container.context_store.append_assistant_message("visible answer")
        self.container.context_store.begin_turn_trace("request-1")
        self.container.context_store.append_partial_output("request-1", "internal partial output")
        self.container.context_store.add_tool_activity(
            "request-1",
            tool_name="bb1_weather",
            phase="started",
        )
        self.container.context_store.mark_turn_failed("request-1", "tool failed")

        response = self.client.get("/context")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            [message["role"] for message in payload["messages"]],
            ["user", "assistant"],
        )
        self.assertEqual(payload["messages"][0]["content"], "hello")
        self.assertEqual(payload["messages"][1]["content"], "visible answer")
        self.assertNotIn("tool_activity", response.text)
        self.assertNotIn("partial_output", response.text)
        self.assertNotIn("failure_detail", response.text)

    def test_reset_context_clears_visible_state_internal_traces_and_streams(self) -> None:
        self.container.context_store.append_user_message("hello")
        self.container.context_store.begin_turn_trace("request-1")
        self.container.context_store.append_partial_output("request-1", "partial")
        self.container.stream_broker.register_request("request-1")
        previous_session_id = self.container.session_registry.session.session_id

        response = self.client.post("/context/reset")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["cleared_messages"], 1)
        self.assertNotEqual(payload["session_id"], previous_session_id)
        self.assertEqual(self.container.context_store.visible_message_count, 0)
        self.assertEqual(self.container.context_store.turn_trace_count, 0)
        self.assertFalse(self.container.stream_broker.has_request("request-1"))