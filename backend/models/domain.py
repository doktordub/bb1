from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class HealthState(StrEnum):
    READY = "ready"
    DEGRADED = "degraded"
    NOT_READY = "not_ready"


class ConversationRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class TurnState(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(slots=True, frozen=True)
class VisibleConversationMessage:
    id: str
    role: ConversationRole
    content: str
    timestamp: datetime


@dataclass(slots=True, frozen=True)
class ToolActivity:
    tool_name: str
    phase: str
    timestamp: datetime


@dataclass(slots=True, frozen=True)
class McpCapability:
    name: str
    description: str
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class TurnTrace:
    request_id: str
    started_at: datetime
    state: TurnState = TurnState.ACTIVE
    completed_at: datetime | None = None
    failure_detail: str | None = None
    partial_output: str = ""
    tool_activity: list[ToolActivity] = field(default_factory=list)


@dataclass(slots=True, frozen=True)
class ComponentHealth:
    state: HealthState
    detail: str


@dataclass(slots=True, frozen=True)
class RuntimeStatus:
    state: HealthState
    detail: str
    agent_name: str
    llm: ComponentHealth
    mcp: ComponentHealth
