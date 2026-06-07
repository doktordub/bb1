from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from backend.agent.context_store import utc_now
from backend.agent.session_registry import ConversationBusyError
from backend.container import AppContainer, get_container
from backend.models.api import ChatAcceptedResponse, ChatRequest
from backend.observability import emit_log

router = APIRouter(tags=["chat"])
logger = logging.getLogger(__name__)


@router.post(
    "/chat",
    response_model=ChatAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    name="post_chat",
)
async def post_chat(
    payload: ChatRequest,
    container: AppContainer = Depends(get_container),
) -> ChatAcceptedResponse:
    request_id = container.session_registry.allocate_request_id()
    accepted_at = utc_now()

    try:
        container.session_registry.try_begin_turn(request_id)
    except ConversationBusyError as exc:
        emit_log(
            logger,
            logging.WARNING,
            "Rejected overlapping chat request.",
            **container.log_context(
                route="post_chat",
                request_id=request_id,
                active_request_id=container.session_registry.active_request_id,
            ),
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    container.context_store.begin_turn_trace(
        request_id,
        started_at=accepted_at,
    )
    container.context_store.append_user_message(
        payload.message,
        timestamp=accepted_at,
    )

    try:
        container.start_turn(request_id, payload.message)
    except Exception as exc:
        container.context_store.mark_turn_failed(request_id, str(exc))
        container.stream_broker.discard_request(request_id)
        if container.session_registry.active_request_id == request_id:
            container.session_registry.end_turn(request_id)
        logger.exception(
            "Failed to dispatch chat turn. | %s",
            container.log_context(
                route="post_chat",
                request_id=request_id,
            ),
        )
        raise

    emit_log(
        logger,
        logging.INFO,
        "Accepted chat request.",
        **container.log_context(route="post_chat", request_id=request_id),
    )

    return ChatAcceptedResponse(
        request_id=request_id,
        status="accepted",
        accepted_at=accepted_at,
        session_id=container.session_registry.session.session_id,
    )