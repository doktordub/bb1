from __future__ import annotations

from pathlib import Path

import pytest

from frontend.app import create_app


def write_config(
    config_path: Path,
    *,
    title: str = "BB1 Chat",
    subtitle: str = "Single-user agent console",
    backend_base_url: str = "http://127.0.0.1:8010",
    request_timeout_seconds: int = 15,
    connect_timeout_seconds: int = 10,
    show_tool_activity: bool = True,
    enable_capability_panel: bool = True,
    max_composer_rows: int = 6,
) -> Path:
    config_path.write_text(
        "\n".join(
            [
                "server:",
                "  host: 127.0.0.1",
                "  port: 8011",
                "  debug: false",
                "",
                "ui:",
                f"  title: {title}",
                f"  subtitle: {subtitle}",
                "",
                "backend:",
                f"  base_url: {backend_base_url}",
                f"  request_timeout_seconds: {request_timeout_seconds}",
                "",
                "stream:",
                f"  connect_timeout_seconds: {connect_timeout_seconds}",
                f"  show_tool_activity: {'true' if show_tool_activity else 'false'}",
                "",
                "ux:",
                f"  enable_capability_panel: {'true' if enable_capability_panel else 'false'}",
                f"  max_composer_rows: {max_composer_rows}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return config_path


@pytest.fixture
def app_factory(tmp_path: Path):
    def factory(**overrides):
        config_path = write_config(
            tmp_path / f"frontend-{len(list(tmp_path.iterdir()))}.yaml",
            **overrides,
        )
        app = create_app(config_path=config_path)
        app.config.update(TESTING=True)
        return app

    return factory


@pytest.fixture
def client(app_factory):
    app = app_factory()
    with app.test_client() as test_client:
        yield test_client