from __future__ import annotations

import httpx
import jwt
import pytest
import respx

from mcp.auth import AuthRegistry
from mcp.clients import RestClient
from mcp.models import AppConfig


JWT_TEST_KEY = "0123456789abcdef0123456789abcdef"


def build_rest_client_config() -> AppConfig:
    return AppConfig.model_validate(
        {
            "http": {
                "default_timeout_seconds": 5,
                "verify_tls": True,
                "max_retries": 1,
            },
            "auth_profiles": {},
            "integrations": {
                "crm": {
                    "base_url": "https://api.example.com/v1",
                    "default_headers": {"Accept": "application/json"},
                    "endpoints": {
                        "customer_lookup": {
                            "tool_name": "get_customer_profile",
                            "description": "Get a customer profile by customer id.",
                            "method": "GET",
                            "path": "/customers/{customer_id}",
                        }
                    },
                }
            },
        }
    )


def build_authenticated_rest_client_config() -> AppConfig:
    return AppConfig.model_validate(
        {
            "http": {
                "default_timeout_seconds": 5,
                "verify_tls": True,
                "max_retries": 1,
            },
            "auth_profiles": {
                "reporting_jwt": {
                    "type": "jwt",
                    "mode": "bearer",
                    "token_env": "REPORTING_API_JWT",
                }
            },
            "integrations": {
                "reporting": {
                    "base_url": "https://reports.example.com/api",
                    "default_auth_profile": "reporting_jwt",
                    "endpoints": {
                        "usage_summary": {
                            "tool_name": "get_usage_summary",
                            "description": "Fetch usage metrics.",
                            "method": "GET",
                            "path": "/usage/summary",
                        }
                    },
                }
            },
        }
    )


@respx.mock
@pytest.mark.asyncio
async def test_rest_client_retries_retryable_status_codes() -> None:
    config = build_rest_client_config()
    registry = AuthRegistry(config, environment={})
    client = RestClient(http_config=config.http, auth_registry=registry)
    responses = iter(
        [
            httpx.Response(503, json={"message": "try again"}),
            httpx.Response(200, json={"customer_id": "123", "name": "Ada"}),
        ]
    )
    respx.get("https://api.example.com/v1/customers/123").mock(
        side_effect=lambda request: next(responses)
    )

    result = await client.execute_endpoint(
        integration_name="crm",
        integration=config.integrations["crm"],
        endpoint_name="customer_lookup",
        endpoint=config.integrations["crm"].endpoints["customer_lookup"],
        path="/customers/123",
    )

    await client.aclose()

    assert result.ok is True
    assert result.data == {"customer_id": "123", "name": "Ada"}
    assert result.meta["attempt_count"] == 2


@respx.mock
@pytest.mark.asyncio
async def test_rest_client_returns_structured_timeout_errors() -> None:
    config = build_rest_client_config()
    registry = AuthRegistry(config, environment={})
    client = RestClient(http_config=config.http, auth_registry=registry)
    respx.get("https://api.example.com/v1/customers/123").mock(
        side_effect=httpx.ReadTimeout("timed out")
    )

    result = await client.execute_endpoint(
        integration_name="crm",
        integration=config.integrations["crm"],
        endpoint_name="customer_lookup",
        endpoint=config.integrations["crm"].endpoints["customer_lookup"],
        path="/customers/123",
    )

    await client.aclose()

    assert result.ok is False
    assert result.error is not None
    assert result.error.type == "timeout_error"
    assert result.meta["attempt_count"] == 2


@respx.mock
@pytest.mark.asyncio
async def test_rest_client_redacts_sensitive_error_payloads() -> None:
    config = build_rest_client_config()
    registry = AuthRegistry(config, environment={})
    client = RestClient(http_config=config.http, auth_registry=registry)
    respx.get("https://api.example.com/v1/customers/123").mock(
        return_value=httpx.Response(
            500,
            headers={"set-cookie": "sessionid=abc123"},
            json={
                "error": "internal_error",
                "refresh_token": "refresh-secret",
                "jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signature",
            },
        )
    )

    result = await client.execute_endpoint(
        integration_name="crm",
        integration=config.integrations["crm"],
        endpoint_name="customer_lookup",
        endpoint=config.integrations["crm"].endpoints["customer_lookup"],
        path="/customers/123",
    )

    await client.aclose()

    assert result.ok is False
    assert result.error is not None
    assert result.error.details["response_headers"]["set-cookie"] == "<redacted>"
    assert result.error.details["response_body"]["refresh_token"] == "<redacted>"
    assert result.error.details["response_body"]["jwt"] == "<redacted>"


@pytest.mark.asyncio
async def test_rest_client_honors_tls_verification_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created_verify_values: list[bool] = []

    class RecordingAsyncClient:
        def __init__(self, *, verify: bool, follow_redirects: bool) -> None:
            created_verify_values.append(verify)

        async def request(self, *args, **kwargs) -> httpx.Response:
            return httpx.Response(200, json={"ok": True})

        async def aclose(self) -> None:
            return None

    monkeypatch.setattr("mcp.clients.rest_client.httpx.AsyncClient", RecordingAsyncClient)

    config = AppConfig.model_validate(
        {
            "http": {
                "default_timeout_seconds": 5,
                "verify_tls": True,
                "max_retries": 1,
            },
            "auth_profiles": {},
            "integrations": {
                "crm": {
                    "base_url": "https://api.example.com/v1",
                    "verify_tls": False,
                    "endpoints": {
                        "customer_lookup": {
                            "tool_name": "get_customer_profile",
                            "description": "Get a customer profile by customer id.",
                            "method": "GET",
                            "path": "/customers/{customer_id}",
                            "auth_profile": "none",
                            "request": {
                                "path_params": ["customer_id"],
                            },
                        }
                    },
                }
            },
        }
    )
    registry = AuthRegistry(config, environment={})
    client = RestClient(http_config=config.http, auth_registry=registry)

    result = await client.execute_endpoint(
        integration_name="crm",
        integration=config.integrations["crm"],
        endpoint_name="customer_lookup",
        endpoint=config.integrations["crm"].endpoints["customer_lookup"],
        path="/customers/123",
    )

    await client.aclose()

    assert result.ok is True
    assert created_verify_values == [False]


@respx.mock
@pytest.mark.asyncio
async def test_rest_client_normalizes_authenticated_401_responses() -> None:
    config = build_authenticated_rest_client_config()
    token = jwt.encode(
        {"sub": "reporting-service", "exp": 4_700_000_000},
        JWT_TEST_KEY,
        algorithm="HS256",
    )
    registry = AuthRegistry(
        config,
        environment={"REPORTING_API_JWT": token},
    )
    client = RestClient(http_config=config.http, auth_registry=registry)
    respx.get("https://reports.example.com/api/usage/summary").mock(
        return_value=httpx.Response(401, json={"error": "unauthorized"})
    )

    result = await client.execute_endpoint(
        integration_name="reporting",
        integration=config.integrations["reporting"],
        endpoint_name="usage_summary",
        endpoint=config.integrations["reporting"].endpoints["usage_summary"],
        path="/usage/summary",
    )

    await client.aclose()

    assert result.ok is False
    assert result.error is not None
    assert result.error.type == "auth_error"
    assert result.error.details["response_body"] == {"error": "unauthorized"}