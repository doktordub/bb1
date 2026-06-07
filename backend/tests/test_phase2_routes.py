from __future__ import annotations

from datetime import datetime
import unittest

from agent_framework import AgentResponse, Message
from fastapi.testclient import TestClient

from backend.agent.capability_cache import CapabilityCache
from backend.app import create_app
from backend.configuration import AppConfig
from backend.container import build_container
from backend.models.domain import ComponentHealth, HealthState


async def _stub_stream_turn_handler(request_id: str, message: str, on_update) -> AgentResponse:
    return AgentResponse(messages=[Message("assistant", ["Stub route response"])])


class _StubMcpGateway:
    def __init__(self, capability_cache: CapabilityCache) -> None:
        self.capability_cache = capability_cache
        self.tool = None

    async def startup(self) -> ComponentHealth:
        return ComponentHealth(
            state=HealthState.DEGRADED,
            detail="MCP discovery is stubbed for route tests.",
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


class Phase2RoutesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client_context = TestClient(_build_test_app())
        self.client = self.client_context.__enter__()
        self.addCleanup(self.client_context.__exit__, None, None, None)
        self.container = self.client.app.state.container
        self.container.stream_turn_handler = _stub_stream_turn_handler

    def test_chat_appends_visible_user_message_to_context(self) -> None:
        response = self.client.post("/chat", json={"message": "  Hello backend  "})

        self.assertEqual(response.status_code, 202)
        payload = response.json()
        self.assertEqual(payload["status"], "accepted")
        self.assertTrue(payload["request_id"])
        self.assertEqual(
            payload["session_id"],
            self.container.session_registry.session.session_id,
        )
        self.assertIsNotNone(
            datetime.fromisoformat(payload["accepted_at"].replace("Z", "+00:00"))
        )

        context_response = self.client.get("/context")
        self.assertEqual(context_response.status_code, 200)
        context_payload = context_response.json()
        self.assertGreaterEqual(len(context_payload["messages"]), 1)

        user_messages = [
            message for message in context_payload["messages"] if message["role"] == "user"
        ]
        self.assertEqual(len(user_messages), 1)
        self.assertEqual(user_messages[0]["content"], "Hello backend")
        self.assertSetEqual(
            set(user_messages[0].keys()),
            {"id", "role", "content", "timestamp"},
        )

    def test_busy_turn_rejects_chat_and_reset(self) -> None:
        self.container.session_registry.try_begin_turn("active-request")
        self.addCleanup(self.container.session_registry.end_turn, "active-request")

        chat_response = self.client.post("/chat", json={"message": "blocked"})
        self.assertEqual(chat_response.status_code, 409)
        self.assertIn("active-request", chat_response.json()["detail"])

        reset_response = self.client.post("/context/reset")
        self.assertEqual(reset_response.status_code, 409)
        self.assertIn("active-request", reset_response.json()["detail"])

    def test_reset_clears_visible_messages_session_state_and_traces(self) -> None:
        self.client.post("/chat", json={"message": "hello"})
        context_before_reset = self.client.get("/context")
        self.assertEqual(context_before_reset.status_code, 200)
        visible_message_count = len(context_before_reset.json()["messages"])

        self.container.session_registry.session.state["example"] = "value"
        self.container.context_store.begin_turn_trace("trace-1")
        self.container.context_store.append_partial_output("trace-1", "partial")
        previous_session_id = self.container.session_registry.session.session_id

        response = self.client.post("/context/reset")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["cleared_messages"], visible_message_count)
        self.assertNotEqual(payload["session_id"], previous_session_id)
        self.assertEqual(self.container.session_registry.session.state, {})
        self.assertEqual(self.container.context_store.turn_trace_count, 0)

        context_response = self.client.get("/context")
        self.assertEqual(context_response.status_code, 200)
        self.assertEqual(context_response.json()["messages"], [])