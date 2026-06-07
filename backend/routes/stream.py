from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sse_starlette.event import ServerSentEvent
from sse_starlette.sse import EventSourceResponse

from backend.agent.update_mapper import build_connected_event
from backend.container import AppContainer, get_container
from backend.observability import emit_log
from backend.stream.broker import UnknownStreamRequestError

router = APIRouter(tags=["chat"])
logger = logging.getLogger(__name__)


@router.get("/chat/stream", name="get_chat_stream")
async def get_chat_stream(
    request_id: str = Query(min_length=1),
    container: AppContainer = Depends(get_container),
) -> EventSourceResponse:
    if not container.stream_broker.has_request(request_id):
        emit_log(
            logger,
            logging.WARNING,
            "Rejected stream request for unknown request_id.",
            **container.log_context(route="get_chat_stream", request_id=request_id),
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown request_id '{request_id}'.",
        )

    async def event_generator():
        delivered_events = 0
        emit_log(
            logger,
            logging.INFO,
            "SSE stream connected.",
            **container.log_context(route="get_chat_stream", request_id=request_id),
        )
        yield _to_sse(build_connected_event(request_id=request_id))
        delivered_events += 1
        try:
            async for event in container.stream_broker.subscribe(request_id):
                yield _to_sse(event)
                delivered_events += 1
        except UnknownStreamRequestError as exc:
            emit_log(
                logger,
                logging.WARNING,
                "Stream subscription lost request state.",
                **container.log_context(route="get_chat_stream", request_id=request_id),
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown request_id '{request_id}'.",
            ) from exc
        finally:
            emit_log(
                logger,
                logging.INFO,
                "SSE stream closed.",
                **container.log_context(
                    route="get_chat_stream",
                    request_id=request_id,
                    delivered_events=delivered_events,
                ),
            )

    return EventSourceResponse(
        event_generator(),
        ping=container.config.stream.heartbeat_seconds,
    )


def _to_sse(event: dict[str, object]) -> ServerSentEvent:
    return ServerSentEvent(
        event=str(event["event"]),
        data=json.dumps(event["data"]),
    )