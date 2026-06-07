from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime

from backend.agent.context_store import utc_now
from backend.models.domain import McpCapability


@dataclass(slots=True)
class CapabilityCache:
    _capabilities: list[McpCapability] = field(default_factory=list)
    updated_at: datetime | None = None

    @property
    def count(self) -> int:
        return len(self._capabilities)

    def replace(self, capabilities: list[McpCapability]) -> None:
        normalized = sorted(capabilities, key=lambda capability: capability.name)
        self._capabilities = [
            McpCapability(
                name=capability.name,
                description=capability.description,
                parameters=deepcopy(capability.parameters),
            )
            for capability in normalized
        ]
        self.updated_at = utc_now()

    def snapshot(self) -> list[McpCapability]:
        return [
            McpCapability(
                name=capability.name,
                description=capability.description,
                parameters=deepcopy(capability.parameters),
            )
            for capability in self._capabilities
        ]