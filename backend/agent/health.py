from __future__ import annotations

from backend.configuration import AppConfig
from backend.models.domain import ComponentHealth, HealthState, RuntimeStatus

INITIAL_MCP_DETAIL = "MCP connectivity and capability discovery have not been initialized yet."


def build_initial_mcp_health() -> ComponentHealth:
    return ComponentHealth(
        state=HealthState.NOT_READY,
        detail=INITIAL_MCP_DETAIL,
    )


def build_runtime_status(
    config: AppConfig,
    *,
    llm_health: ComponentHealth,
    mcp_health: ComponentHealth,
) -> RuntimeStatus:
    if llm_health.state == HealthState.READY and mcp_health.state == HealthState.READY:
        detail = "LLM runtime and MCP capability discovery are ready."
    elif llm_health.state == HealthState.READY and mcp_health.state == HealthState.NOT_READY:
        detail = "LLM runtime is ready. MCP capability discovery is pending startup initialization."
    elif llm_health.state == HealthState.READY:
        detail = "Backend started in degraded mode because MCP capability discovery is not ready."
    elif mcp_health.state == HealthState.READY:
        detail = "Backend started in degraded mode because the LLM runtime is not ready."
    else:
        detail = (
            "Backend started in degraded mode because the LLM runtime and MCP capability "
            "discovery are not ready."
        )

    overall_state = (
        HealthState.READY
        if llm_health.state == HealthState.READY and mcp_health.state == HealthState.READY
        else HealthState.DEGRADED
    )

    return RuntimeStatus(
        state=overall_state,
        detail=detail,
        agent_name=config.agent.name,
        llm=llm_health,
        mcp=mcp_health,
    )