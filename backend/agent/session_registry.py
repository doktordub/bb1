from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from threading import Lock
from uuid import uuid4

from agent_framework import AgentSession


class ConversationBusyError(RuntimeError):
    def __init__(self, action: str, active_request_id: str | None = None):
        if active_request_id:
            message = (
                f"Cannot {action} while request '{active_request_id}' is still active."
            )
        else:
            message = f"Cannot {action} while another chat turn is active."

        super().__init__(message)
        self.active_request_id = active_request_id


class SessionRegistry:
    def __init__(self, reject_overlapping_requests: bool = True):
        self._reject_overlapping_requests = reject_overlapping_requests
        self._session = AgentSession()
        self._turn_lock = Lock()
        self._active_request_id: str | None = None

    @property
    def session(self) -> AgentSession:
        return self._session

    @property
    def active_request_id(self) -> str | None:
        return self._active_request_id

    @property
    def is_turn_active(self) -> bool:
        return self._turn_lock.locked()

    def allocate_request_id(self) -> str:
        return str(uuid4())

    def try_begin_turn(self, request_id: str) -> AgentSession:
        if not self._turn_lock.acquire(blocking=False):
            raise ConversationBusyError(
                action="start a new chat turn",
                active_request_id=self._active_request_id,
            )

        self._active_request_id = request_id
        return self._session

    @asynccontextmanager
    async def admitted_turn(self, request_id: str):
        if self._reject_overlapping_requests:
            self.try_begin_turn(request_id)
        else:
            await asyncio.to_thread(self._turn_lock.acquire)
            self._active_request_id = request_id

        try:
            yield self._session
        finally:
            self.end_turn(request_id)

    def end_turn(self, request_id: str) -> None:
        if not self._turn_lock.locked():
            raise RuntimeError("Cannot end a turn when no active turn exists.")

        if self._active_request_id != request_id:
            raise RuntimeError(
                f"Cannot end turn '{request_id}' while '{self._active_request_id}' is active."
            )

        self._active_request_id = None
        self._turn_lock.release()

    def reset(self) -> AgentSession:
        if self.is_turn_active:
            raise ConversationBusyError(
                action="reset conversation state",
                active_request_id=self._active_request_id,
            )

        self._session = AgentSession()
        return self._session