from __future__ import annotations

import io
import json
from urllib.error import HTTPError
from urllib.parse import urlsplit

from frontend import app as frontend_app


class FakeJsonResponse:
    def __init__(self, payload, *, status: int = 200, content_type: str = "application/json"):
        self._body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.status = status
        self.headers = {"Content-Type": content_type}

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeSocket:
    def __init__(self):
        self.timeout_values = []

    def settimeout(self, value):
        self.timeout_values.append(value)


class FakeStreamResponse:
    def __init__(
        self,
        *,
        status: int = 200,
        lines: list[bytes] | None = None,
        body: bytes = b"",
        content_type: str = "text/event-stream",
    ):
        self.status = status
        self._lines = list(lines or [])
        self._body = body
        self._content_type = content_type
        self.closed = False

    def getheader(self, name: str, default=None):
        if name.lower() == "content-type":
            return self._content_type
        return default

    def readline(self) -> bytes:
        if self._lines:
            return self._lines.pop(0)
        return b""

    def read(self) -> bytes:
        return self._body

    def close(self):
        self.closed = True


class FakeStreamConnection:
    def __init__(self, host: str, port: int, timeout: int, response: FakeStreamResponse):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.response = response
        self.request_calls = []
        self.sock = FakeSocket()
        self.closed = False

    def request(self, method: str, target_path: str, headers: dict[str, str] | None = None):
        self.request_calls.append({
            "method": method,
            "target_path": target_path,
            "headers": headers or {},
        })

    def getresponse(self) -> FakeStreamResponse:
        return self.response

    def close(self):
        self.closed = True


def make_http_error(url: str, status: int, payload: dict[str, object]) -> HTTPError:
    return HTTPError(
        url=url,
        code=status,
        msg="backend error",
        hdrs={"Content-Type": "application/json"},
        fp=io.BytesIO(json.dumps(payload).encode("utf-8")),
    )


def test_bootstrap_proxy_routes_support_the_documented_startup_sequence(app_factory, monkeypatch):
    recorded_calls = []
    responses = {
        "/status": {
            "status": "degraded",
            "detail": "MCP connectivity is degraded but the LLM path remains ready.",
            "agent_name": "bb1",
            "llm": {"state": "ready", "detail": "LLM is available."},
            "mcp": {"state": "degraded", "detail": "Capability cache is stale."},
        },
        "/context": {
            "messages": [
                {
                    "id": "msg-1",
                    "role": "assistant",
                    "content": "Recovered committed history.",
                    "timestamp": "2026-06-06T09:30:00Z",
                }
            ]
        },
        "/mcp/capabilities": {
            "capabilities": [
                {
                    "name": "search_repo",
                    "description": "Searches the local repository.",
                    "parameters": {"query": {"type": "string"}},
                }
            ],
            "updated_at": "2026-06-06T09:35:00Z",
        },
    }

    def fake_urlopen(request, timeout):
        path = urlsplit(request.full_url).path
        recorded_calls.append((path, request.get_method(), timeout, request.data))
        return FakeJsonResponse(responses[path])

    monkeypatch.setattr(frontend_app, "urlopen", fake_urlopen)
    client = app_factory().test_client()

    status_response = client.get("/api/status")
    context_response = client.get("/api/context")
    capabilities_response = client.get("/api/mcp/capabilities")

    assert status_response.status_code == 200
    assert status_response.get_json()["status"] == "degraded"
    assert context_response.status_code == 200
    assert context_response.get_json()["messages"][0]["content"] == "Recovered committed history."
    assert capabilities_response.status_code == 200
    assert capabilities_response.get_json()["capabilities"][0]["name"] == "search_repo"
    assert recorded_calls == [
        ("/status", "GET", 15, None),
        ("/context", "GET", 15, None),
        ("/mcp/capabilities", "GET", 15, None),
    ]


def test_chat_submission_and_reset_conflict_follow_backend_transport_contract(app_factory, monkeypatch):
    forwarded_calls = []
    accepted_payload = {
        "request_id": "req-123",
        "status": "accepted",
        "accepted_at": "2026-06-06T09:40:00Z",
        "session_id": "session-1",
    }

    def fake_urlopen(request, timeout):
        path = urlsplit(request.full_url).path
        body = json.loads(request.data.decode("utf-8")) if request.data else None
        forwarded_calls.append((path, request.get_method(), timeout, body))

        if path == "/chat":
            return FakeJsonResponse(accepted_payload, status=202)

        if path == "/context/reset":
            raise make_http_error(
                request.full_url,
                409,
                {"detail": "Reset is blocked while the current turn is still active."},
            )

        raise AssertionError(f"Unexpected backend call: {path}")

    monkeypatch.setattr(frontend_app, "urlopen", fake_urlopen)
    client = app_factory().test_client()

    chat_response = client.post("/api/chat", json={"message": "Summarize the degraded MCP state."})
    reset_response = client.post("/api/context/reset")

    assert chat_response.status_code == 202
    assert chat_response.get_json() == accepted_payload
    assert reset_response.status_code == 409
    assert reset_response.get_json() == {
        "detail": "Reset is blocked while the current turn is still active.",
    }
    assert forwarded_calls == [
        ("/chat", "POST", 15, {"message": "Summarize the degraded MCP state."}),
        ("/context/reset", "POST", 15, None),
    ]


def test_request_scoped_stream_requires_request_id(client):
    response = client.get("/api/chat/stream")

    assert response.status_code == 400
    assert response.get_json() == {"detail": "Missing required request_id."}


def test_request_scoped_stream_proxies_sse_lines_without_buffering(app_factory, monkeypatch):
    stream_response = FakeStreamResponse(
        lines=[
            b"event: connected\n",
            b'data: {"request_id": "req-123", "timestamp": "2026-06-06T09:42:00Z"}\n',
            b"\n",
            b"event: token\n",
            b'data: {"request_id": "req-123", "text": "Hello"}\n',
            b"\n",
            b"event: complete\n",
            b'data: {"request_id": "req-123", "message": "Hello"}\n',
            b"\n",
        ]
    )
    created = {}

    def fake_connection(host, port, timeout):
        connection = FakeStreamConnection(host, port, timeout, stream_response)
        created["connection"] = connection
        return connection

    monkeypatch.setattr(frontend_app, "HTTPConnection", fake_connection)
    client = app_factory(connect_timeout_seconds=7).test_client()

    response = client.get("/api/chat/stream?request_id=req-123")
    body = b"".join(response.response)
    connection = created["connection"]

    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/event-stream")
    assert response.headers["Cache-Control"] == "no-cache"
    assert response.headers["X-Accel-Buffering"] == "no"
    assert b"event: connected\n" in body
    assert b"event: token\n" in body
    assert b"event: complete\n" in body
    assert connection.host == "127.0.0.1"
    assert connection.port == 8010
    assert connection.timeout == 7
    assert connection.request_calls == [
        {
            "method": "GET",
            "target_path": "/chat/stream?request_id=req-123",
            "headers": {
                "Accept": "text/event-stream",
                "Cache-Control": "no-cache",
            },
        }
    ]
    assert connection.sock.timeout_values == [None]
    assert stream_response.closed is True
    assert connection.closed is True


def test_request_scoped_stream_preserves_backend_error_payloads(app_factory, monkeypatch):
    stream_response = FakeStreamResponse(
        status=503,
        body=json.dumps({"detail": "Stream is unavailable."}).encode("utf-8"),
        content_type="application/json",
    )
    created = {}

    def fake_connection(host, port, timeout):
        connection = FakeStreamConnection(host, port, timeout, stream_response)
        created["connection"] = connection
        return connection

    monkeypatch.setattr(frontend_app, "HTTPConnection", fake_connection)
    client = app_factory().test_client()

    response = client.get("/api/chat/stream?request_id=req-123")
    connection = created["connection"]

    assert response.status_code == 503
    assert response.get_json() == {"detail": "Stream is unavailable."}
    assert stream_response.closed is True
    assert connection.closed is True