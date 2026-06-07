from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from backend.agent.context_store import utc_now
from backend.agent.session_registry import ConversationBusyError
from backend.container import AppContainer, get_container
from backend.models.api import ContextResponse, ResetContextResponse
from backend.observability import emit_log

router = APIRouter(tags=["context"])
logger = logging.getLogger(__name__)


@router.get("/context", response_model=ContextResponse, name="get_context")
async def get_context(
    container: AppContainer = Depends(get_container),
) -> ContextResponse:
    messages = container.context_store.list_visible_messages()
    emit_log(
        logger,
        logging.INFO,
        "Returned visible conversation context.",
        **container.log_context(route="get_context", message_count=len(messages)),
    )
    return ContextResponse.from_domain(messages)


@router.post(
    "/context/reset",
    response_model=ResetContextResponse,
    name="reset_context",
)
async def reset_context(
    container: AppContainer = Depends(get_container),
) -> ResetContextResponse:
    try:
        cleared_messages = container.reset_conversation()
    except ConversationBusyError as exc:
        emit_log(
            logger,
            logging.WARNING,
            "Rejected context reset during active turn.",
            **container.log_context(
                route="reset_context",
                active_request_id=container.session_registry.active_request_id,
            ),
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    emit_log(
        logger,
        logging.INFO,
        "Reset conversation state.",
        **container.log_context(route="reset_context", cleared_messages=cleared_messages),
    )

    return ResetContextResponse(
        cleared_messages=cleared_messages,
        reset_at=utc_now(),
        session_id=container.session_registry.session.session_id,
    )