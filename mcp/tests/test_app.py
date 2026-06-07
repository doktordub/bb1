from __future__ import annotations

from pathlib import Path
import textwrap

import pytest

from mcp.app import create_app
from mcp.configuration import ConfigurationError


class FakeServer:
    def __init__(self) -> None:
        self.registered_tools: dict[str, dict[str, object]] = {}

    def tool(self, *, name: str, description: str):
        def decorator(handler):
            self.registered_tools[name] = {
                "description": description,
                "handler": handler,
            }
            return handler

        return decorator


def build_fake_server(*args, **kwargs) -> FakeServer:
    return FakeServer()


def write_config(tmp_path: Path, content: str) -> Path:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(textwrap.dedent(content).strip() + "\n", encoding="utf-8")
    return config_path


def test_create_app_degrades_and_skips_invalid_endpoint_when_non_strict(tmp_path: Path) -> None:
    config_path = write_config(
        tmp_path,
        """
        server:
          strict_startup: false

        tools:
          web_search:
            enabled: false

        auth_profiles:
          crm_oauth2:
            type: oauth2
            grant_type: client_credentials
            token_url: https://login.example.com/oauth2/token
            client_id_env: CRM_CLIENT_ID
            client_secret_env: CRM_CLIENT_SECRET

        integrations:
          crm:
            base_url: https://api.example.com/v1
            endpoints:
              valid_lookup:
                tool_name: valid_lookup
                description: Valid lookup.
                method: GET
                path: /customers/{customer_id}
                auth_profile: none
                request:
                  path_params:
                    - customer_id
              broken_lookup:
                tool_name: broken_lookup
                description: Broken lookup.
                method: GET
                path: /customers/{customer_id}
                auth_profile: missing_profile
                request:
                  path_params:
                    - customer_id
        """,
    )

    server, state = create_app(
        config_path=config_path,
        environment={},
        server_factory=build_fake_server,
    )

    assert state.health.status == "degraded"
    assert [item.tool_name for item in state.health.disabled_tools] == ["broken_lookup"]
    assert "valid_lookup" in state.health.published_tools
    assert "broken_lookup" not in state.health.published_tools
    assert isinstance(server, FakeServer)
    assert set(server.registered_tools) == {"valid_lookup"}


def test_create_app_fails_fast_for_invalid_endpoint_in_strict_mode(tmp_path: Path) -> None:
    config_path = write_config(
        tmp_path,
        """
        server:
          strict_startup: true

        tools:
          web_search:
            enabled: false

        integrations:
          crm:
            base_url: https://api.example.com/v1
            endpoints:
              broken_lookup:
                tool_name: broken_lookup
                description: Broken lookup.
                method: GET
                path: /customers/{customer_id}
                request:
                  path_params: []
        """,
    )

    with pytest.raises(ConfigurationError, match="broken_lookup"):
        create_app(
            config_path=config_path,
            environment={},
            server_factory=build_fake_server,
        )


def test_create_app_records_auth_dependency_warnings_without_disabling_tools(
    tmp_path: Path,
) -> None:
    config_path = write_config(
        tmp_path,
        """
        server:
          strict_startup: true

        tools:
          web_search:
            enabled: false

        auth_profiles:
          crm_oauth2:
            type: oauth2
            grant_type: client_credentials
            token_url: https://login.example.com/oauth2/token
            client_id_env: CRM_CLIENT_ID
            client_secret_env: CRM_CLIENT_SECRET

        integrations:
          crm:
            base_url: https://api.example.com/v1
            default_auth_profile: crm_oauth2
            endpoints:
              secure_lookup:
                tool_name: secure_lookup
                description: Secure lookup.
                method: GET
                path: /customers/{customer_id}
                request:
                  path_params:
                    - customer_id
        """,
    )

    server, state = create_app(
        config_path=config_path,
        environment={},
        server_factory=build_fake_server,
    )

    assert state.health.status == "ready"
    assert state.health.disabled_tools == []
    dependency = next(item for item in state.health.dependency_state if item.name == "crm_oauth2")
    assert dependency.status == "warning"
    assert dependency.affected_tools == ["secure_lookup"]
    assert isinstance(server, FakeServer)
    assert set(server.registered_tools) == {"secure_lookup"}