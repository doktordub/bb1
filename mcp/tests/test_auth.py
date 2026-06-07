from __future__ import annotations

import time
from urllib.parse import parse_qsl

import httpx
import jwt
import pytest
import respx

from mcp.auth import AuthError, AuthRegistry, JwtAuthAdapter, OAuth1AuthAdapter, OAuth2AuthAdapter
from mcp.models import AppConfig, HttpConfig, OAuth2AuthProfile, OAuthProfile


JWT_TEST_KEY = "0123456789abcdef0123456789abcdef"


def build_auth_test_config() -> AppConfig:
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
                },
                "partner_oauth": {
                    "type": "oauth",
                    "consumer_key_env": "PARTNER_CONSUMER_KEY",
                    "consumer_secret_env": "PARTNER_CONSUMER_SECRET",
                    "access_token_env": "PARTNER_ACCESS_TOKEN",
                    "token_secret_env": "PARTNER_TOKEN_SECRET",
                },
            },
            "integrations": {
                "reporting": {
                    "base_url": "https://reports.example.com/api",
                    "default_auth_profile": "reporting_jwt",
                    "endpoints": {
                        "usage_summary": {
                            "tool_name": "get_usage_summary",
                            "description": "Fetch aggregated usage metrics.",
                            "method": "GET",
                            "path": "/usage/summary",
                        },
                        "public_usage": {
                            "tool_name": "get_public_usage",
                            "description": "Fetch public usage metrics.",
                            "method": "GET",
                            "path": "/usage/public",
                            "auth_profile": "none",
                        },
                    },
                },
            },
        }
    )


def test_auth_registry_resolves_integration_defaults_and_none_override() -> None:
    token = jwt.encode(
        {"sub": "user-1", "exp": int(time.time()) + 300},
        JWT_TEST_KEY,
        algorithm="HS256",
    )
    config = build_auth_test_config()
    registry = AuthRegistry(config, environment={"REPORTING_API_JWT": token})

    default_endpoint = config.integrations["reporting"].endpoints["usage_summary"]
    default_resolved = registry.resolve(
        integration_name="reporting",
        endpoint_name="usage_summary",
        integration=config.integrations["reporting"],
        endpoint=default_endpoint,
    )
    assert default_resolved.auth_mode == "jwt"
    assert default_resolved.profile_name == "reporting_jwt"

    public_endpoint = config.integrations["reporting"].endpoints["public_usage"]
    public_resolved = registry.resolve(
        integration_name="reporting",
        endpoint_name="public_usage",
        integration=config.integrations["reporting"],
        endpoint=public_endpoint,
    )
    assert public_resolved.auth_mode == "none"
    assert public_resolved.profile_name is None


@pytest.mark.asyncio
async def test_jwt_auth_adapter_attaches_bearer_authorization_header() -> None:
    token = jwt.encode(
        {"sub": "user-1", "exp": int(time.time()) + 300},
        JWT_TEST_KEY,
        algorithm="HS256",
    )
    adapter = JwtAuthAdapter(
        build_auth_test_config().auth_profiles["reporting_jwt"],
        environment={"REPORTING_API_JWT": token},
    )

    headers = await adapter.get_headers()

    assert headers == {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_jwt_auth_adapter_rejects_expired_bearer_token() -> None:
    expired_token = jwt.encode(
        {"sub": "user-1", "exp": int(time.time()) - 60},
        JWT_TEST_KEY,
        algorithm="HS256",
    )
    adapter = JwtAuthAdapter(
        build_auth_test_config().auth_profiles["reporting_jwt"],
        environment={"REPORTING_API_JWT": expired_token},
    )

    with pytest.raises(AuthError, match="expired"):
        await adapter.get_headers()


@pytest.mark.asyncio
async def test_oauth1_auth_adapter_signs_requests() -> None:
    adapter = OAuth1AuthAdapter(
        OAuthProfile(
            type="oauth",
            consumer_key_env="PARTNER_CONSUMER_KEY",
            consumer_secret_env="PARTNER_CONSUMER_SECRET",
            access_token_env="PARTNER_ACCESS_TOKEN",
            token_secret_env="PARTNER_TOKEN_SECRET",
            signature_method="HMAC-SHA1",
        ),
        environment={
            "PARTNER_CONSUMER_KEY": "consumer-key",
            "PARTNER_CONSUMER_SECRET": "consumer-secret",
            "PARTNER_ACCESS_TOKEN": "access-token",
            "PARTNER_TOKEN_SECRET": "token-secret",
        },
    )

    auth = await adapter.get_httpx_auth()
    request = httpx.Request("GET", "https://partner.example.net/orders/42")
    signed_request = next(auth.auth_flow(request))

    assert signed_request.headers["Authorization"].startswith("OAuth ")
    assert "oauth_signature=" in signed_request.headers["Authorization"]


@respx.mock
@pytest.mark.asyncio
async def test_oauth2_auth_adapter_caches_client_credentials_tokens() -> None:
    token_route = respx.post("https://login.example.com/oauth2/token").mock(
        return_value=httpx.Response(
            200,
            json={
                "access_token": "token-123",
                "token_type": "Bearer",
                "expires_in": 3600,
            },
        )
    )
    adapter = OAuth2AuthAdapter(
        OAuth2AuthProfile(
            type="oauth2",
            grant_type="client_credentials",
            token_url="https://login.example.com/oauth2/token",
            client_id_env="CRM_CLIENT_ID",
            client_secret_env="CRM_CLIENT_SECRET",
            scopes=["customers.read"],
        ),
        environment={
            "CRM_CLIENT_ID": "client-id",
            "CRM_CLIENT_SECRET": "client-secret",
        },
        http_config=HttpConfig(default_timeout_seconds=5, verify_tls=True, max_retries=1),
    )

    first_headers = await adapter.get_headers()
    second_headers = await adapter.get_headers()

    assert first_headers == {"Authorization": "Bearer token-123"}
    assert second_headers == first_headers
    assert token_route.call_count == 1


@respx.mock
@pytest.mark.asyncio
async def test_oauth2_auth_adapter_reuses_rotated_refresh_tokens() -> None:
    requests: list[dict[str, str]] = []
    responses = iter(
        [
            httpx.Response(
                200,
                json={
                    "access_token": "token-1",
                    "token_type": "Bearer",
                    "expires_in": 0,
                    "refresh_token": "rotated-refresh-token",
                },
            ),
            httpx.Response(
                200,
                json={
                    "access_token": "token-2",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "refresh_token": "rotated-refresh-token",
                },
            ),
        ]
    )

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(dict(parse_qsl(request.content.decode("utf-8"))))
        return next(responses)

    token_route = respx.post("https://login.example.com/oauth2/token").mock(side_effect=respond)
    adapter = OAuth2AuthAdapter(
        OAuth2AuthProfile(
            type="oauth2",
            grant_type="refresh_token",
            token_url="https://login.example.com/oauth2/token",
            client_id_env="CRM_CLIENT_ID",
            client_secret_env="CRM_CLIENT_SECRET",
            refresh_token_env="CRM_REFRESH_TOKEN",
        ),
        environment={
            "CRM_CLIENT_ID": "client-id",
            "CRM_CLIENT_SECRET": "client-secret",
            "CRM_REFRESH_TOKEN": "initial-refresh-token",
        },
        http_config=HttpConfig(default_timeout_seconds=5, verify_tls=True, max_retries=1),
    )

    first_headers = await adapter.get_headers()
    second_headers = await adapter.get_headers()

    assert first_headers == {"Authorization": "Bearer token-1"}
    assert second_headers == {"Authorization": "Bearer token-2"}
    assert requests == [
        {"grant_type": "refresh_token", "refresh_token": "initial-refresh-token"},
        {"grant_type": "refresh_token", "refresh_token": "rotated-refresh-token"},
    ]
    assert token_route.call_count == 2