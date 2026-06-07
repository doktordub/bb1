from __future__ import annotations

from typing import Any

from pydantic import Field, model_validator

from .config import StrictModel


class ToolError(StrictModel):
    type: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ToolResult(StrictModel):
    ok: bool
    tool: str
    integration: str | None = None
    endpoint: str | None = None
    status_code: int | None = None
    data: Any = None
    error: ToolError | None = None
    meta: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_envelope(self) -> "ToolResult":
        if self.ok and self.error is not None:
            raise ValueError("Successful tool results cannot include an error.")
        if not self.ok and self.error is None:
            raise ValueError("Failed tool results must include an error.")
        return self

    @classmethod
    def success(
        cls,
        *,
        tool: str,
        integration: str | None = None,
        endpoint: str | None = None,
        status_code: int | None = None,
        data: Any = None,
        meta: dict[str, Any] | None = None,
    ) -> "ToolResult":
        return cls(
            ok=True,
            tool=tool,
            integration=integration,
            endpoint=endpoint,
            status_code=status_code,
            data=data,
            error=None,
            meta=dict(meta or {}),
        )

    @classmethod
    def failure(
        cls,
        *,
        tool: str,
        integration: str | None = None,
        endpoint: str | None = None,
        status_code: int | None = None,
        error_type: str,
        message: str,
        details: dict[str, Any] | None = None,
        data: Any = None,
        meta: dict[str, Any] | None = None,
    ) -> "ToolResult":
        return cls(
            ok=False,
            tool=tool,
            integration=integration,
            endpoint=endpoint,
            status_code=status_code,
            data=data,
            error=ToolError(
                type=error_type,
                message=message,
                details=dict(details or {}),
            ),
            meta=dict(meta or {}),
        )


__all__ = ["ToolError", "ToolResult"]