from __future__ import annotations

import json
import unittest

from agent_framework import AgentResponse, AgentResponseUpdate, Content, Message
from fastapi.testclient import TestClient

from backend.agent.capability_cache import CapabilityCache
from backend.agent.runtime import RuntimeUnavailableError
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
            detail="MCP discovery is stubbed for Phase 5 route tests.",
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
    await on_update(
        AgentResponseUpdate(
            contents=[Content.from_text("Hello ")],
        )
    )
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


async def _streaming_failure_handler(request_id: str, message: str, on_update) -> AgentResponse:
    await on_update(
        AgentResponseUpdate(
            contents=[Content.from_text("Partial output")],
        )
    )
    raise RuntimeUnavailableError("LLM runtime is not ready.")


class Phase5RouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client_context = TestClient(_build_test_app())
        self.client = self.client_context.__enter__()
        self.addCleanup(self.client_context.__exit__, None, None, None)
        self.container = self.client.app.state.container

    def test_chat_stream_replays_connected_token_tool_and_complete_events(self) -> None:
        self.container.stream_turn_handler = _streaming_success_handler

        post_response = self.client.post("/chat", json={"message": "hello"})

        self.assertEqual(post_response.status_code, 202)
        request_id = post_response.json()["request_id"]

        stream_response = self.client.get(f"/chat/stream?request_id={request_id}")
        self.assertEqual(stream_response.status_code, 200)
        self.assertEqual(stream_response.headers["content-type"], "text/event-stream; charset=utf-8")

        parsed_events = _parse_sse_events(stream_response.text)
        self.assertEqual(
            [event["event"] for event in parsed_events],
            ["connected", "token", "tool_status", "token", "tool_status", "complete"],
        )
        self.assertEqual(parsed_events[1]["data"]["text"], "Hello ")
        self.assertEqual(parsed_events[2]["data"]["tool_name"], "bb1_weather")
        self.assertEqual(parsed_events[2]["data"]["phase"], "started")
        self.assertEqual(parsed_events[3]["data"]["text"], "world")
        self.assertEqual(parsed_events[4]["data"]["phase"], "completed")
        self.assertEqual(parsed_events[5]["data"]["message"], "Hello world")

        context_response = self.client.get("/context")
        self.assertEqual(context_response.status_code, 200)
        messages = context_response.json()["messages"]
        self.assertEqual([message["role"] for message in messages], ["user", "assistant"])
        self.assertEqual(messages[-1]["content"], "Hello world")

    def test_chat_stream_emits_error_and_does_not_commit_assistant_message(self) -> None:
        self.container.stream_turn_handler = _streaming_failure_handler

        post_response = self.client.post("/chat", json={"message": "hello"})

        self.assertEqual(post_response.status_code, 202)
        request_id = post_response.json()["request_id"]

        stream_response = self.client.get(f"/chat/stream?request_id={request_id}")
        self.assertEqual(stream_response.status_code, 200)

        parsed_events = _parse_sse_events(stream_response.text)
        self.assertEqual(
            [event["event"] for event in parsed_events],
            ["connected", "token", "error"],
        )
        self.assertEqual(parsed_events[2]["data"]["detail"], "LLM runtime is not ready.")

        context_response = self.client.get("/context")
        self.assertEqual(context_response.status_code, 200)
        messages = context_response.json()["messages"]
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["role"], "user")
        self.assertEqual(messages[0]["content"], "hello")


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