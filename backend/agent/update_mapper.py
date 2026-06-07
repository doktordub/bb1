from __future__ import annotations

from datetime import datetime
from typing import Any

from agent_framework import AgentResponse, AgentResponseUpdate, Content

from backend.agent.context_store import utc_now


def _event_timestamp(timestamp: datetime | None = None) -> datetime:
    return timestamp or utc_now()


def build_connected_event(*, request_id: str, timestamp: datetime | None = None) -> dict[str, Any]:
    return {
        "event": "connected",
        "data": {
            "request_id": request_id,
            "timestamp": _event_timestamp(timestamp).isoformat().replace("+00:00", "Z"),
        },
    }


def build_update_events(
    request_id: str,
    update: AgentResponseUpdate,
    *,
    timestamp: datetime | None = None,
) -> list[dict[str, Any]]:
    event_timestamp = _event_timestamp(timestamp).isoformat().replace("+00:00", "Z")
    events: list[dict[str, Any]] = []

    if update.text:
        events.append(
            {
                "event": "token",
                "data": {
                    "request_id": request_id,
                    "timestamp": event_timestamp,
                    "text": update.text,
                },
            }
        )

    for content in update.contents:
        tool_status_event = _build_tool_status_event(
            request_id=request_id,
            content=content,
            timestamp=event_timestamp,
        )
        if tool_status_event is not None:
            events.append(tool_status_event)

    return events


def build_complete_event(
    request_id: str,
    response: AgentResponse[Any],
    *,
    timestamp: datetime | None = None,
) -> dict[str, Any]:
    return {
        "event": "complete",
        "data": {
            "request_id": request_id,
            "timestamp": _event_timestamp(timestamp).isoformat().replace("+00:00", "Z"),
            "message": response.text,
        },
    }


def build_error_event(
    request_id: str,
    detail: str,
    *,
    timestamp: datetime | None = None,
) -> dict[str, Any]:
    return {
        "event": "error",
        "data": {
            "request_id": request_id,
            "timestamp": _event_timestamp(timestamp).isoformat().replace("+00:00", "Z"),
            "detail": detail,
        },
    }


def _build_tool_status_event(
    *,
    request_id: str,
    content: Content,
    timestamp: str,
) -> dict[str, Any] | None:
    if content.type == "mcp_server_tool_call":
        return {
            "event": "tool_status",
            "data": {
                "request_id": request_id,
                "timestamp": timestamp,
                "tool_name": content.tool_name or "unknown",
                "phase": "started",
            },
        }

    if content.type == "mcp_server_tool_result":
        return {
            "event": "tool_status",
            "data": {
                "request_id": request_id,
                "timestamp": timestamp,
                "tool_name": content.tool_name or "unknown",
                "phase": "completed",
            },
        }

    return None