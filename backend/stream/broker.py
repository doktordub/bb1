from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from threading import Lock
from typing import Any

TERMINAL_EVENTS = {"complete", "error"}


class UnknownStreamRequestError(KeyError):
    pass


@dataclass(slots=True)
class _RequestStream:
    events: list[dict[str, Any]] = field(default_factory=list)
    subscribers: set[asyncio.Queue[dict[str, Any]]] = field(default_factory=set)
    completed: bool = False


class StreamBroker:
    def __init__(self) -> None:
        self._streams: dict[str, _RequestStream] = {}
        self._lock = Lock()

    def register_request(self, request_id: str) -> None:
        with self._lock:
            self._streams.setdefault(request_id, _RequestStream())

    def has_request(self, request_id: str) -> bool:
        with self._lock:
            return request_id in self._streams

    def discard_request(self, request_id: str) -> None:
        with self._lock:
            self._streams.pop(request_id, None)

    def clear(self) -> None:
        with self._lock:
            self._streams.clear()

    async def publish(self, event: dict[str, Any]) -> None:
        request_id = _require_request_id(event)
        with self._lock:
            stream = self._streams.setdefault(request_id, _RequestStream())
            stream.events.append(event)
            if event.get("event") in TERMINAL_EVENTS:
                stream.completed = True
            subscribers = list(stream.subscribers)

        for subscriber in subscribers:
            subscriber.put_nowait(event)

    def subscribe(self, request_id: str) -> AsyncIterator[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        with self._lock:
            stream = self._streams.get(request_id)
            if stream is None:
                raise UnknownStreamRequestError(request_id)

            backlog = list(stream.events)
            completed = stream.completed
            if not completed:
                stream.subscribers.add(queue)

        async def _iterator() -> AsyncIterator[dict[str, Any]]:
            try:
                for event in backlog:
                    yield event

                if completed:
                    return

                while True:
                    event = await queue.get()
                    yield event
                    if event.get("event") in TERMINAL_EVENTS:
                        return
            finally:
                with self._lock:
                    stream = self._streams.get(request_id)
                    if stream is not None:
                        stream.subscribers.discard(queue)

        return _iterator()


def _require_request_id(event: dict[str, Any]) -> str:
    data = event.get("data")
    if not isinstance(data, dict):
        raise ValueError("SSE events must include a dict payload under 'data'.")

    request_id = data.get("request_id")
    if not isinstance(request_id, str) or not request_id:
        raise ValueError("SSE events must include a non-empty request_id.")

    return request_id