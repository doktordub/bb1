from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
import socket
import subprocess
import sys
import time
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
STARTUP_TIMEOUT_SECONDS = 60
SHUTDOWN_TIMEOUT_SECONDS = 10
POLL_INTERVAL_SECONDS = 0.5


@dataclass(frozen=True, slots=True)
class ServiceSpec:
    name: str
    command: tuple[str, ...]
    cwd: Path


@dataclass(slots=True)
class RunningService:
    spec: ServiceSpec
    process: subprocess.Popen[bytes]


ValidationResult = tuple[bool, str]
ResponseValidator = Callable[[int, str], ValidationResult]


def venv_python(service_name: str) -> Path:
    script_path = Path("Scripts/python.exe") if os.name == "nt" else Path("bin/python")
    return ROOT / service_name / ".venv" / script_path


def require_existing_path(path: Path, description: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"{description} does not exist: {path}")


def build_service_specs() -> list[ServiceSpec]:
    mcp_python = venv_python("mcp")
    backend_python = venv_python("backend")
    frontend_python = venv_python("frontend")
    mcp_app = ROOT / "mcp" / "app.py"
    frontend_app = ROOT / "frontend" / "app.py"

    for path, description in (
        (mcp_python, "MCP interpreter"),
        (backend_python, "backend interpreter"),
        (frontend_python, "frontend interpreter"),
        (mcp_app, "MCP entrypoint"),
        (frontend_app, "frontend entrypoint"),
    ):
        require_existing_path(path, description)

    return [
        ServiceSpec(
            name="MCP",
            command=(str(mcp_python), str(mcp_app)),
            cwd=ROOT,
        ),
        ServiceSpec(
            name="backend",
            command=(
                str(backend_python),
                "-m",
                "uvicorn",
                "backend.app:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8010",
            ),
            cwd=ROOT,
        ),
        ServiceSpec(
            name="frontend",
            command=(str(frontend_python), str(frontend_app)),
            cwd=ROOT / "frontend",
        ),
    ]


def start_service(spec: ServiceSpec) -> RunningService:
    print(f"[start] {spec.name}: {' '.join(spec.command)}", flush=True)
    process = subprocess.Popen(spec.command, cwd=spec.cwd)
    return RunningService(spec=spec, process=process)


def ensure_running(running: RunningService) -> None:
    exit_code = running.process.poll()
    if exit_code is not None:
        raise RuntimeError(f"{running.spec.name} exited unexpectedly with code {exit_code}.")


def wait_for_tcp(host: str, port: int, timeout_seconds: float, running: RunningService) -> None:
    deadline = time.monotonic() + timeout_seconds
    last_error: OSError | None = None
    while time.monotonic() < deadline:
        ensure_running(running)
        try:
            with socket.create_connection((host, port), timeout=1):
                print(f"[ready] {running.spec.name}: tcp://{host}:{port}", flush=True)
                return
        except OSError as error:
            last_error = error
            time.sleep(POLL_INTERVAL_SECONDS)

    detail = f": {last_error}" if last_error else ""
    raise TimeoutError(f"Timed out waiting for {running.spec.name} on {host}:{port}{detail}")


def wait_for_http(
    url: str,
    timeout_seconds: float,
    running: RunningService,
    validator: ResponseValidator,
) -> str:
    deadline = time.monotonic() + timeout_seconds
    last_error: Exception | None = None
    request = Request(url, headers={"Accept": "application/json"})

    while time.monotonic() < deadline:
        ensure_running(running)
        try:
            with urlopen(request, timeout=3) as response:
                body = response.read().decode("utf-8", errors="replace")
                ok, detail = validator(response.status, body)
                if ok:
                    print(f"[ready] {running.spec.name}: {url} ({detail})", flush=True)
                    return body
                last_error = RuntimeError(detail)
        except HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            ok, detail = validator(error.code, body)
            if ok:
                print(f"[ready] {running.spec.name}: {url} ({detail})", flush=True)
                return body
            last_error = RuntimeError(detail)
        except (URLError, OSError) as error:
            last_error = error

        time.sleep(POLL_INTERVAL_SECONDS)

    detail = f": {last_error}" if last_error else ""
    raise TimeoutError(f"Timed out waiting for {running.spec.name} at {url}{detail}")


def validate_backend_status(status_code: int, body: str) -> ValidationResult:
    if status_code != 200:
        return False, f"unexpected HTTP {status_code}"

    try:
        payload = json.loads(body)
    except json.JSONDecodeError as error:
        return False, f"invalid JSON response: {error}"

    overall_status = payload.get("status")
    mcp_status = payload.get("mcp", {}).get("state")

    if overall_status not in {"ready", "degraded"}:
        return False, f"backend status is {overall_status!r}"

    if mcp_status not in {"ready", "degraded"}:
        return False, f"backend MCP state is {mcp_status!r}"

    return True, f"backend status={overall_status}, mcp={mcp_status}"


def validate_frontend_status(status_code: int, body: str) -> ValidationResult:
    if status_code != 200:
        return False, f"unexpected HTTP {status_code}"

    try:
        payload = json.loads(body)
    except json.JSONDecodeError as error:
        return False, f"invalid JSON response: {error}"

    status = payload.get("status")
    if status not in {"ready", "degraded"}:
        return False, f"frontend proxy returned backend status {status!r}"

    return True, f"frontend proxy status={status}"


def validate_capabilities(status_code: int, body: str) -> ValidationResult:
    if status_code != 200:
        return False, f"unexpected HTTP {status_code}"

    try:
        payload = json.loads(body)
    except json.JSONDecodeError as error:
        return False, f"invalid JSON response: {error}"

    capabilities = payload.get("capabilities")
    if not isinstance(capabilities, list):
        return False, "capabilities payload is not a list"

    return True, f"capabilities={len(capabilities)}"


def stop_services(running_services: list[RunningService]) -> None:
    for running in reversed(running_services):
        process = running.process
        if process.poll() is not None:
            continue

        print(f"[stop] {running.spec.name}", flush=True)
        process.terminate()
        try:
            process.wait(timeout=SHUTDOWN_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=SHUTDOWN_TIMEOUT_SECONDS)


def monitor_services(running_services: list[RunningService]) -> int:
    try:
        while True:
            for running in running_services:
                exit_code = running.process.poll()
                if exit_code is not None:
                    print(
                        f"[exit] {running.spec.name} stopped unexpectedly with code {exit_code}.",
                        flush=True,
                    )
                    return exit_code or 1
            time.sleep(1)
    except KeyboardInterrupt:
        print("[stop] received interrupt", flush=True)
        return 0


def main() -> int:
    running_services: list[RunningService] = []
    try:
        specs = build_service_specs()

        mcp = start_service(specs[0])
        running_services.append(mcp)
        wait_for_tcp("127.0.0.1", 9000, STARTUP_TIMEOUT_SECONDS, mcp)

        backend = start_service(specs[1])
        running_services.append(backend)
        wait_for_http(
            "http://127.0.0.1:8010/status",
            STARTUP_TIMEOUT_SECONDS,
            backend,
            validate_backend_status,
        )
        wait_for_http(
            "http://127.0.0.1:8010/mcp/capabilities",
            STARTUP_TIMEOUT_SECONDS,
            backend,
            validate_capabilities,
        )

        frontend = start_service(specs[2])
        running_services.append(frontend)
        wait_for_http(
            "http://127.0.0.1:8011/api/status",
            STARTUP_TIMEOUT_SECONDS,
            frontend,
            validate_frontend_status,
        )
        wait_for_http(
            "http://127.0.0.1:8011/api/mcp/capabilities",
            STARTUP_TIMEOUT_SECONDS,
            frontend,
            validate_capabilities,
        )

        print("[ready] all services are running", flush=True)
        print("[url] MCP: http://127.0.0.1:9000/mcp", flush=True)
        print("[url] backend: http://127.0.0.1:8010/status", flush=True)
        print("[url] frontend: http://127.0.0.1:8011", flush=True)
        return monitor_services(running_services)
    except Exception as error:
        print(f"[error] {error}", file=sys.stderr, flush=True)
        return 1
    finally:
        stop_services(running_services)


if __name__ == "__main__":
    raise SystemExit(main())