from __future__ import annotations

import json
import re


def extract_runtime_config(html: str) -> dict[str, object]:
    match = re.search(
        r'<script id="runtime-config" type="application/json">(.*?)</script>',
        html,
        re.DOTALL,
    )
    assert match is not None
    return json.loads(match.group(1))


def test_chat_shell_renders_main_route_with_runtime_config(client):
    response = client.get("/")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    runtime_config = extract_runtime_config(html)

    assert "<title>BB1 Chat</title>" in html
    assert "BB1 Operator Console" in html
    assert runtime_config["ui"] == {
        "title": "BB1 Chat",
        "subtitle": "Single-user agent console",
    }
    assert runtime_config["backend"]["base_url"] == "http://127.0.0.1:8010"
    assert runtime_config["backend"]["api_base_url"] == "/api"
    assert runtime_config["stream"]["connect_timeout_seconds"] == 10
    assert runtime_config["stream"]["show_tool_activity"] is True
    assert runtime_config["ux"]["enable_capability_panel"] is True
    assert runtime_config["ux"]["max_composer_rows"] == 6


def test_chat_shell_injects_custom_runtime_config_without_hard_coding_browser_urls(app_factory):
    app = app_factory(
        title="BB1 Smoke UI",
        subtitle="Proxy contract check",
        backend_base_url="http://backend.internal:9010",
        request_timeout_seconds=21,
        connect_timeout_seconds=7,
        show_tool_activity=False,
        enable_capability_panel=False,
        max_composer_rows=4,
    )

    response = app.test_client().get("/")
    html = response.get_data(as_text=True)
    runtime_config = extract_runtime_config(html)

    assert response.status_code == 200
    assert "BB1 Smoke UI" in html
    assert "http://backend.internal:9010" in html
    assert runtime_config["ui"] == {
        "title": "BB1 Smoke UI",
        "subtitle": "Proxy contract check",
    }
    assert runtime_config["backend"] == {
        "base_url": "http://backend.internal:9010",
        "request_timeout_seconds": 21,
        "api_base_url": "/api",
    }
    assert runtime_config["stream"] == {
        "connect_timeout_seconds": 7,
        "show_tool_activity": False,
    }
    assert runtime_config["ux"] == {
        "enable_capability_panel": False,
        "max_composer_rows": 4,
    }


def test_chat_shell_exposes_accessibility_hooks_for_skip_navigation_and_overlays(client):
    response = client.get("/")

    assert response.status_code == 200
    html = response.get_data(as_text=True)

    assert '<a class="skip-link" href="#main-content">Skip to chat workspace</a>' in html
    assert '<main id="main-content" class="workspace" aria-label="BB1 chat workspace">' in html
    assert 'data-open-diagnostics aria-haspopup="dialog" aria-controls="diagnostics-drawer" aria-expanded="false"' in html
    assert 'id="diagnostics-drawer" class="side-rail" data-diagnostics-drawer aria-label="Diagnostics and operator context" data-drawer-open="false"' in html
    assert 'data-open-reset-modal aria-haspopup="dialog" aria-controls="reset-modal" aria-expanded="false"' in html
    assert 'id="reset-modal" class="modal-shell" data-reset-modal role="dialog" aria-modal="true"' in html
    assert 'data-toast-region aria-live="polite" aria-atomic="true"' in html
    assert 'data-live-region aria-live="polite" aria-atomic="true"' in html


def test_chat_shell_keeps_long_backend_values_in_runtime_config_for_wrapped_diagnostics(app_factory):
    app = app_factory(
        backend_base_url="http://very-long-backend-hostname.internal.example.net:9010/api/agent/runtime/status",
    )

    response = app.test_client().get("/")
    html = response.get_data(as_text=True)
    runtime_config = extract_runtime_config(html)

    assert response.status_code == 200
    assert runtime_config["backend"]["base_url"] == (
        "http://very-long-backend-hostname.internal.example.net:9010/api/agent/runtime/status"
    )
    assert 'data-meta-backend' in html
    assert 'data-meta-status' in html
    assert 'data-meta-stream' in html