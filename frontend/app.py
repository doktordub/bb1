from __future__ import annotations

import json
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import Flask, Response, jsonify, render_template, request, stream_with_context
import yaml
from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ServerConfig(StrictModel):
    host: str = "127.0.0.1"
    port: int = 8011
    debug: bool = False


class UiConfig(StrictModel):
    title: str
    subtitle: str


class BackendConfig(StrictModel):
    base_url: str
    request_timeout_seconds: int = 15


class StreamConfig(StrictModel):
    connect_timeout_seconds: int = 10
    show_tool_activity: bool = True


class UxConfig(StrictModel):
    enable_capability_panel: bool = True
    max_composer_rows: int = 6


class FrontendConfig(StrictModel):
    server: ServerConfig = Field(default_factory=ServerConfig)
    ui: UiConfig
    backend: BackendConfig
    stream: StreamConfig = Field(default_factory=StreamConfig)
    ux: UxConfig = Field(default_factory=UxConfig)


def default_config_path() -> Path:
    return Path(__file__).resolve().with_name("config.yaml")


def load_config(config_path: Path | None = None) -> FrontendConfig:
    resolved_path = config_path or default_config_path()
    with resolved_path.open("r", encoding="utf-8") as config_file:
        raw_config = yaml.safe_load(config_file) or {}
    return FrontendConfig.model_validate(raw_config)


def build_runtime_config(config: FrontendConfig) -> dict[str, object]:
    backend_config = config.backend.model_dump(mode="json")
    backend_config["api_base_url"] = "/api"
    return {
        "ui": config.ui.model_dump(mode="json"),
        "backend": backend_config,
        "stream": config.stream.model_dump(mode="json"),
        "ux": config.ux.model_dump(mode="json"),
    }


def build_backend_url(config: FrontendConfig, path: str) -> str:
    return f"{config.backend.base_url.rstrip('/')}/{path.lstrip('/')}"


def backend_unavailable_response(base_url: str, error: object) -> tuple[Response, int]:
    reason = getattr(error, "reason", error)
    detail = getattr(reason, "strerror", None) or str(reason or error)
    return jsonify({
        "detail": f"Could not reach backend at {base_url}: {detail}",
    }), 502


def proxy_backend_json(
    config: FrontendConfig,
    path: str,
    *,
    method: str = "GET",
    payload: dict[str, object] | None = None,
) -> Response:
    encoded_payload = None
    if payload is not None:
        encoded_payload = json.dumps(payload).encode("utf-8")

    backend_request = Request(
        build_backend_url(config, path),
        data=encoded_payload,
        headers={
            "Accept": "application/json",
            **({"Content-Type": "application/json"} if payload is not None else {}),
        },
        method=method,
    )

    try:
        with urlopen(backend_request, timeout=config.backend.request_timeout_seconds) as backend_response:
            return Response(
                backend_response.read(),
                status=backend_response.status,
                content_type=backend_response.headers.get("Content-Type", "application/json"),
            )
    except HTTPError as error:
        return Response(
            error.read(),
            status=error.code,
            content_type=error.headers.get("Content-Type", "application/json"),
        )
    except URLError as error:
        return backend_unavailable_response(config.backend.base_url, error)


def proxy_backend_stream(
    config: FrontendConfig,
    path: str,
    *,
    query_params: dict[str, str] | None = None,
) -> Response:
    backend_url = urlsplit(build_backend_url(config, path))
    connection_class = HTTPSConnection if backend_url.scheme == "https" else HTTPConnection
    connection_port = backend_url.port or (443 if backend_url.scheme == "https" else 80)
    connection = connection_class(
        backend_url.hostname,
        connection_port,
        timeout=config.stream.connect_timeout_seconds,
    )

    target_path = backend_url.path or "/"
    if backend_url.query:
        target_path = f"{target_path}?{backend_url.query}"

    forwarded_query = urlencode(query_params or {}, doseq=True)
    if forwarded_query:
        separator = "&" if "?" in target_path else "?"
        target_path = f"{target_path}{separator}{forwarded_query}"

    try:
        connection.request(
            "GET",
            target_path,
            headers={
                "Accept": "text/event-stream",
                "Cache-Control": "no-cache",
            },
        )
        backend_response = connection.getresponse()
    except OSError as error:
        connection.close()
        return backend_unavailable_response(config.backend.base_url, error)

    if backend_response.status >= 400:
        try:
            body = backend_response.read()
            content_type = backend_response.getheader("Content-Type", "application/json")
        finally:
            backend_response.close()
            connection.close()
        return Response(body, status=backend_response.status, content_type=content_type)

    if connection.sock is not None:
        connection.sock.settimeout(None)

    def generate_stream():
        try:
            while True:
                chunk = backend_response.readline()
                if not chunk:
                    break
                yield chunk
        finally:
            backend_response.close()
            connection.close()

    return Response(
        stream_with_context(generate_stream()),
        status=backend_response.status,
        content_type=backend_response.getheader("Content-Type", "text/event-stream"),
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
        direct_passthrough=True,
    )


def create_app(*, config_path: Path | None = None) -> Flask:
    config = load_config(config_path)
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["BB1_CONFIG"] = config
    app.config["BB1_CONFIG_PATH"] = str(config_path or default_config_path())
    app.config["BB1_RUNTIME_CONFIG"] = build_runtime_config(config)

    @app.get("/")
    def chat_shell() -> str:
        return render_template(
            "chat.html",
            title=config.ui.title,
            subtitle=config.ui.subtitle,
            runtime_config=app.config["BB1_RUNTIME_CONFIG"],
        )

    @app.get("/api/status")
    def proxy_status() -> Response:
        return proxy_backend_json(config, "/status")

    @app.get("/api/context")
    def proxy_context() -> Response:
        return proxy_backend_json(config, "/context")

    @app.get("/api/mcp/capabilities")
    def proxy_capabilities() -> Response:
        return proxy_backend_json(config, "/mcp/capabilities")

    @app.post("/api/chat")
    def proxy_chat() -> Response:
        return proxy_backend_json(
            config,
            "/chat",
            method="POST",
            payload=request.get_json(silent=True) or {},
        )

    @app.get("/api/chat/stream")
    def proxy_chat_stream() -> Response:
        request_id = (request.args.get("request_id") or "").strip()
        if not request_id:
            return jsonify({"detail": "Missing required request_id."}), 400
        return proxy_backend_stream(
            config,
            "/chat/stream",
            query_params={"request_id": request_id},
        )

    @app.post("/api/context/reset")
    def proxy_reset_context() -> Response:
        return proxy_backend_json(config, "/context/reset", method="POST")

    return app


app = create_app()


if __name__ == "__main__":
    app_config = app.config["BB1_CONFIG"]
    app.run(
        host=app_config.server.host,
        port=app_config.server.port,
        debug=app_config.server.debug,
    )