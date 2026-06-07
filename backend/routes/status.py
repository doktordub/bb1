from __future__ import annotations

import logging

from fastapi import APIRouter, Depends

from backend.container import AppContainer, get_container
from backend.models.api import StatusResponse
from backend.observability import emit_log

router = APIRouter(tags=["status"])
logger = logging.getLogger(__name__)


@router.get("/status", response_model=StatusResponse, name="get_status")
async def get_status(
    container: AppContainer = Depends(get_container),
) -> StatusResponse:
    emit_log(
        logger,
        logging.INFO,
        "Returned backend status snapshot.",
        **container.log_context(
            route="get_status",
            overall_state=container.status.state.value,
            llm_state=container.status.llm.state.value,
            mcp_state=container.status.mcp.state.value,
        ),
    )
    return StatusResponse.from_domain(container.status)
