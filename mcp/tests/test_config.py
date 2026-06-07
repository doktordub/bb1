from __future__ import annotations

from pathlib import Path
import textwrap

import pytest
from pydantic import ValidationError

from mcp.app import create_app
from mcp.configuration import ConfigurationError, load_config, validate_config


def write_config(tmp_path: Path, content: str) -> Path:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(textwrap.dedent(content).strip() + "\n", encoding="utf-8")
    return config_path


def test_load_config_requires_endpoint_description(tmp_path: Path) -> None:
    config_path = write_config(
        tmp_path,
        """
        tools:
          web_search:
            enabled: false

        integrations:
          crm:
            base_url: https://api.example.com/v1
            endpoints:
              customer_lookup:
                tool_name: get_customer_profile
                method: GET
                path: /customers/{customer_id}
                request:
                  path_params:
                    - customer_id
        """,
    )

    with pytest.raises(ValidationError, match="description"):
        load_config(config_path=config_path, environment={})


def test_validate_config_rejects_duplicate_tool_names(tmp_path: Path) -> None:
    config_path = write_config(
        tmp_path,
        """
        tools:
          web_search:
            enabled: false

        integrations:
          crm:
            base_url: https://api.example.com/v1
            endpoints:
              customer_lookup:
                tool_name: duplicate_tool
                description: Lookup a customer.
                method: GET
                path: /customers/{customer_id}
                request:
                  path_params:
                    - customer_id
          reporting:
            base_url: https://reports.example.com/api
            endpoints:
              usage_summary:
                tool_name: duplicate_tool
                description: Fetch usage metrics.
                method: GET
                path: /usage/summary
        """,
    )

    config = load_config(config_path=config_path, environment={})

    with pytest.raises(ConfigurationError, match="Duplicate MCP tool name 'duplicate_tool'"):
        validate_config(config)


def test_validate_config_rejects_unknown_auth_profiles(tmp_path: Path) -> None:
    config_path = write_config(
        tmp_path,
        """
        tools:
          web_search:
            enabled: false

        integrations:
          crm:
            base_url: https://api.example.com/v1
            default_auth_profile: missing_profile
            endpoints:
              customer_lookup:
                tool_name: get_customer_profile
                description: Lookup a customer.
                method: GET
                path: /customers/{customer_id}
                request:
                  path_params:
                    - customer_id
        """,
    )

    config = load_config(config_path=config_path, environment={})

    with pytest.raises(ConfigurationError, match="missing_profile"):
        validate_config(config)


@pytest.mark.parametrize(
    ("config_fragment", "expected_message"),
    [
        (
            """
            integrations:
              crm:
                base_url: api.example.com/v1
                endpoints: {}
            """,
            "integration base_url must start with http:// or https://.",
        ),
        (
            """
            auth_profiles:
              crm_oauth2:
                type: oauth2
                grant_type: client_credentials
                token_url: login.example.com/oauth2/token
                client_id_env: CRM_CLIENT_ID
                client_secret_env: CRM_CLIENT_SECRET
            """,
            "oauth2 token_url must start with http:// or https://.",
        ),
    ],
)
def test_load_config_rejects_invalid_http_scheme(
    tmp_path: Path,
    config_fragment: str,
    expected_message: str,
) -> None:
    config_path = write_config(
        tmp_path,
    "\n".join(
      [
        "tools:",
        "  web_search:",
        "    enabled: false",
        "",
        textwrap.dedent(config_fragment).strip(),
      ]
    ),
    )

    with pytest.raises(ValidationError, match=expected_message):
        load_config(config_path=config_path, environment={})


def test_create_app_degrades_duplicate_tool_names_when_non_strict(tmp_path: Path) -> None:
    config_path = write_config(
        tmp_path,
        """
        server:
          strict_startup: false

        tools:
          web_search:
            enabled: false

        integrations:
          crm:
            base_url: https://api.example.com/v1
            endpoints:
              customer_lookup:
                tool_name: duplicate_tool
                description: Lookup a customer.
                method: GET
                path: /customers/{customer_id}
                request:
                  path_params:
                    - customer_id
              customer_lookup_duplicate:
                tool_name: duplicate_tool
                description: Lookup a customer again.
                method: GET
                path: /customers/{customer_id}
                request:
                  path_params:
                    - customer_id
        """,
    )

    _, state = create_app(config_path=config_path, environment={})

    assert state.health.status == "degraded"
    assert [item.tool_name for item in state.health.disabled_tools] == ["duplicate_tool"]


def test_create_app_fails_duplicate_tool_names_when_strict(tmp_path: Path) -> None:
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
              customer_lookup:
                tool_name: duplicate_tool
                description: Lookup a customer.
                method: GET
                path: /customers/{customer_id}
                request:
                  path_params:
                    - customer_id
              customer_lookup_duplicate:
                tool_name: duplicate_tool
                description: Lookup a customer again.
                method: GET
                path: /customers/{customer_id}
                request:
                  path_params:
                    - customer_id
        """,
    )

    with pytest.raises(ConfigurationError, match="duplicate_tool"):
        create_app(config_path=config_path, environment={})