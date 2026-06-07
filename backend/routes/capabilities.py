from __future__ import annotations

import logging

from fastapi import APIRouter, Depends

from backend.container import AppContainer, get_container
from backend.models.api import McpCapabilitiesResponse
from backend.observability import emit_log

router = APIRouter(tags=["mcp"])
logger = logging.getLogger(__name__)


@router.get(
    "/mcp/capabilities",
    response_model=McpCapabilitiesResponse,
    name="get_mcp_capabilities",
)
async def get_mcp_capabilities(
    container: AppContainer = Depends(get_container),
) -> McpCapabilitiesResponse:
    capabilities = container.capability_cache.snapshot()
    emit_log(
        logger,
        logging.INFO,
        "Returned cached MCP capability snapshot.",
        **container.log_context(
            route="get_mcp_capabilities",
            capability_count=len(capabilities),
        ),
    )
    return McpCapabilitiesResponse.from_domain(
        capabilities,
        updated_at=container.capability_cache.updated_at,
    )