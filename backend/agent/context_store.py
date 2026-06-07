from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from backend.models.domain import (
    ConversationRole,
    ToolActivity,
    TurnState,
    TurnTrace,
    VisibleConversationMessage,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ContextStore:
    def __init__(self, max_visible_messages: int):
        if max_visible_messages <= 0:
            raise ValueError("max_visible_messages must be greater than zero.")

        self._max_visible_messages = max_visible_messages
        self._visible_messages: list[VisibleConversationMessage] = []
        self._turn_traces: dict[str, TurnTrace] = {}

    @property
    def visible_message_count(self) -> int:
        return len(self._visible_messages)

    @property
    def turn_trace_count(self) -> int:
        return len(self._turn_traces)

    def list_visible_messages(self) -> list[VisibleConversationMessage]:
        return list(self._visible_messages)

    def append_user_message(
        self,
        content: str,
        *,
        timestamp: datetime | None = None,
    ) -> VisibleConversationMessage:
        return self.append_visible_message(
            role=ConversationRole.USER,
            content=content,
            timestamp=timestamp,
        )

    def append_assistant_message(
        self,
        content: str,
        *,
        timestamp: datetime | None = None,
    ) -> VisibleConversationMessage:
        return self.append_visible_message(
            role=ConversationRole.ASSISTANT,
            content=content,
            timestamp=timestamp,
        )

    def append_visible_message(
        self,
        role: ConversationRole,
        content: str,
        *,
        timestamp: datetime | None = None,
    ) -> VisibleConversationMessage:
        normalized_content = content.strip()
        if not normalized_content:
            raise ValueError("Visible conversation messages must not be empty.")

        message = VisibleConversationMessage(
            id=str(uuid4()),
            role=role,
            content=normalized_content,
            timestamp=timestamp or utc_now(),
        )
        self._visible_messages.append(message)
        self._trim_visible_messages()
        return message

    def begin_turn_trace(
        self,
        request_id: str,
        *,
        started_at: datetime | None = None,
    ) -> TurnTrace:
        trace = TurnTrace(request_id=request_id, started_at=started_at or utc_now())
        self._turn_traces[request_id] = trace
        return trace

    def append_partial_output(self, request_id: str, content: str) -> TurnTrace:
        trace = self._require_trace(request_id)
        if content:
            trace.partial_output += content
        return trace

    def add_tool_activity(
        self,
        request_id: str,
        *,
        tool_name: str,
        phase: str,
        occurred_at: datetime | None = None,
    ) -> TurnTrace:
        trace = self._require_trace(request_id)
        trace.tool_activity.append(
            ToolActivity(
                tool_name=tool_name,
                phase=phase,
                timestamp=occurred_at or utc_now(),
            )
        )
        return trace

    def mark_turn_completed(
        self,
        request_id: str,
        *,
        completed_at: datetime | None = None,
    ) -> TurnTrace:
        trace = self._require_trace(request_id)
        trace.state = TurnState.COMPLETED
        trace.completed_at = completed_at or utc_now()
        trace.failure_detail = None
        trace.partial_output = ""
        return trace

    def mark_turn_failed(
        self,
        request_id: str,
        failure_detail: str,
        *,
        completed_at: datetime | None = None,
    ) -> TurnTrace:
        trace = self._require_trace(request_id)
        trace.state = TurnState.FAILED
        trace.completed_at = completed_at or utc_now()
        trace.failure_detail = failure_detail
        return trace

    def clear(self) -> None:
        self._visible_messages.clear()
        self._turn_traces.clear()

    def _trim_visible_messages(self) -> None:
        overflow = len(self._visible_messages) - self._max_visible_messages
        if overflow > 0:
            del self._visible_messages[:overflow]

    def _require_trace(self, request_id: str) -> TurnTrace:
        try:
            return self._turn_traces[request_id]
        except KeyError as exc:
            raise KeyError(f"No turn trace found for request_id '{request_id}'.") from exc