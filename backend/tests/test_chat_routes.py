from __future__ import annotations

import json
import unittest

from agent_framework import AgentResponse, AgentResponseUpdate, Content, Message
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
            detail="MCP discovery is stubbed for chat route tests.",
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


async def _streaming_success_handler(request_id: str, message: str, on_update) -> AgentResponse:
    await on_update(AgentResponseUpdate(contents=[Content.from_text("Hello ")]))
    await on_update(
        AgentResponseUpdate(
            contents=[
                Content.from_mcp_server_tool_call(
                    call_id="call-1",
                    tool_name="bb1_weather",
                )
            ],
        )
    )
    tool_result = Content.from_mcp_server_tool_result(call_id="call-1")
    tool_result.tool_name = "bb1_weather"
    await on_update(AgentResponseUpdate(contents=[tool_result, Content.from_text("world")]))
    return AgentResponse(messages=[Message("assistant", ["Hello world"])])


class ChatRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client_context = TestClient(_build_test_app())
        self.client = self.client_context.__enter__()
        self.addCleanup(self.client_context.__exit__, None, None, None)
        self.container = self.client.app.state.container
        self.container.stream_turn_handler = _streaming_success_handler

    def test_post_chat_streams_events_and_restores_visible_context_after_reconnect(self) -> None:
        post_response = self.client.post("/chat", json={"message": "hello"})

        self.assertEqual(post_response.status_code, 202)
        request_id = post_response.json()["request_id"]

        first_stream_response = self.client.get(f"/chat/stream?request_id={request_id}")
        second_stream_response = self.client.get(f"/chat/stream?request_id={request_id}")

        self.assertEqual(first_stream_response.status_code, 200)
        self.assertEqual(second_stream_response.status_code, 200)

        first_events = _parse_sse_events(first_stream_response.text)
        second_events = _parse_sse_events(second_stream_response.text)
        self.assertEqual(
            [event["event"] for event in first_events],
            ["connected", "token", "tool_status", "token", "tool_status", "complete"],
        )
        self.assertEqual(
            [event["event"] for event in second_events],
            ["connected", "token", "tool_status", "token", "tool_status", "complete"],
        )
        self.assertEqual(second_events[-1]["data"]["message"], "Hello world")

        context_response = self.client.get("/context")
        self.assertEqual(context_response.status_code, 200)
        self.assertEqual(
            context_response.json()["messages"],
            [
                {
                    "id": context_response.json()["messages"][0]["id"],
                    "role": "user",
                    "content": "hello",
                    "timestamp": context_response.json()["messages"][0]["timestamp"],
                },
                {
                    "id": context_response.json()["messages"][1]["id"],
                    "role": "assistant",
                    "content": "Hello world",
                    "timestamp": context_response.json()["messages"][1]["timestamp"],
                },
            ],
        )

    def test_stream_route_returns_404_for_unknown_request(self) -> None:
        response = self.client.get("/chat/stream?request_id=missing")

        self.assertEqual(response.status_code, 404)
        self.assertIn("Unknown request_id 'missing'.", response.json()["detail"])


def _parse_sse_events(body: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    current_event: str | None = None
    current_data: str | None = None

    for line in body.splitlines():
        if line.startswith("event: "):
            current_event = line[len("event: ") :]
            continue

        if line.startswith("data: "):
            current_data = line[len("data: ") :]
            continue

        if not line and current_event is not None and current_data is not None:
            events.append(
                {
                    "event": current_event,
                    "data": json.loads(current_data),
                }
            )
            current_event = None
            current_data = None

    if current_event is not None and current_data is not None:
        events.append(
            {
                "event": current_event,
                "data": json.loads(current_data),
            }
        )

    return events