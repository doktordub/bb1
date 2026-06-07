from __future__ import annotations

from datetime import datetime, timezone
import unittest

from agent_framework import AgentResponse, AgentResponseUpdate, Content, Message

from backend.agent.update_mapper import (
    build_complete_event,
    build_connected_event,
    build_error_event,
    build_update_events,
)


class StreamMappingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.timestamp = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    def test_connected_event_includes_request_id_and_timestamp(self) -> None:
        event = build_connected_event(
            request_id="request-1",
            timestamp=self.timestamp,
        )

        self.assertEqual(
            event,
            {
                "event": "connected",
                "data": {
                    "request_id": "request-1",
                    "timestamp": "2026-01-02T03:04:05Z",
                },
            },
        )

    def test_update_mapper_emits_token_and_tool_status_events(self) -> None:
        update = AgentResponseUpdate(
            contents=[
                Content.from_text("Hello"),
                Content.from_mcp_server_tool_call(
                    call_id="call-1",
                    tool_name="bb1_weather",
                ),
                Content.from_mcp_server_tool_result(
                    call_id="call-1",
                ),
            ]
        )

        events = build_update_events(
            "request-1",
            update,
            timestamp=self.timestamp,
        )

        self.assertEqual(
            events,
            [
                {
                    "event": "token",
                    "data": {
                        "request_id": "request-1",
                        "timestamp": "2026-01-02T03:04:05Z",
                        "text": "Hello",
                    },
                },
                {
                    "event": "tool_status",
                    "data": {
                        "request_id": "request-1",
                        "timestamp": "2026-01-02T03:04:05Z",
                        "tool_name": "bb1_weather",
                        "phase": "started",
                    },
                },
                {
                    "event": "tool_status",
                    "data": {
                        "request_id": "request-1",
                        "timestamp": "2026-01-02T03:04:05Z",
                        "tool_name": "unknown",
                        "phase": "completed",
                    },
                },
            ],
        )

    def test_complete_and_error_events_use_structured_payloads(self) -> None:
        response = AgentResponse(
            messages=[Message("assistant", ["Done"])],
        )

        complete_event = build_complete_event(
            "request-1",
            response,
            timestamp=self.timestamp,
        )
        error_event = build_error_event(
            "request-1",
            "Runtime is unavailable.",
            timestamp=self.timestamp,
        )

        self.assertEqual(
            complete_event,
            {
                "event": "complete",
                "data": {
                    "request_id": "request-1",
                    "timestamp": "2026-01-02T03:04:05Z",
                    "message": "Done",
                },
            },
        )
        self.assertEqual(
            error_event,
            {
                "event": "error",
                "data": {
                    "request_id": "request-1",
                    "timestamp": "2026-01-02T03:04:05Z",
                    "detail": "Runtime is unavailable.",
                },
            },
        )