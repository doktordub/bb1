from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.models.domain import McpCapability, RuntimeStatus, VisibleConversationMessage


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ComponentStatusResponse(ApiModel):
    state: str
    detail: str


class StatusResponse(ApiModel):
    status: str
    detail: str
    agent_name: str
    llm: ComponentStatusResponse
    mcp: ComponentStatusResponse

    @classmethod
    def from_domain(cls, runtime_status: RuntimeStatus) -> "StatusResponse":
        return cls(
            status=runtime_status.state.value,
            detail=runtime_status.detail,
            agent_name=runtime_status.agent_name,
            llm=ComponentStatusResponse(
                state=runtime_status.llm.state.value,
                detail=runtime_status.llm.detail,
            ),
            mcp=ComponentStatusResponse(
                state=runtime_status.mcp.state.value,
                detail=runtime_status.mcp.detail,
            ),
        )


class McpCapabilityResponse(ApiModel):
    name: str
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_domain(cls, capability: McpCapability) -> "McpCapabilityResponse":
        return cls(
            name=capability.name,
            description=capability.description,
            parameters=capability.parameters,
        )


class McpCapabilitiesResponse(ApiModel):
    capabilities: list[McpCapabilityResponse]
    updated_at: datetime | None = None

    @classmethod
    def from_domain(
        cls,
        capabilities: list[McpCapability],
        *,
        updated_at: datetime | None,
    ) -> "McpCapabilitiesResponse":
        return cls(
            capabilities=[
                McpCapabilityResponse.from_domain(capability)
                for capability in capabilities
            ],
            updated_at=updated_at,
        )


class ChatRequest(ApiModel):
    message: str = Field(min_length=1)

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("message must not be empty")
        return normalized


class ChatAcceptedResponse(ApiModel):
    request_id: str
    status: str
    accepted_at: datetime
    session_id: str


class ConversationMessageResponse(ApiModel):
    id: str
    role: str
    content: str
    timestamp: datetime

    @classmethod
    def from_domain(
        cls,
        message: VisibleConversationMessage,
    ) -> "ConversationMessageResponse":
        return cls(
            id=message.id,
            role=message.role.value,
            content=message.content,
            timestamp=message.timestamp,
        )


class ContextResponse(ApiModel):
    messages: list[ConversationMessageResponse]

    @classmethod
    def from_domain(
        cls,
        messages: list[VisibleConversationMessage],
    ) -> "ContextResponse":
        return cls(
            messages=[
                ConversationMessageResponse.from_domain(message)
                for message in messages
            ]
        )


class ResetContextResponse(ApiModel):
    cleared_messages: int
    reset_at: datetime
    session_id: str