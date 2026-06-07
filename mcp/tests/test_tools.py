from __future__ import annotations

import asyncio

import httpx
import pytest
import respx

from mcp.app import build_server, register_tools_with_environment
from mcp.auth import AuthRegistry
from mcp.clients import RestClient
from mcp.models import AppConfig
from mcp.tools import build_rest_endpoint_tools, build_web_search_tool
from mcp.tools.web_search import TimeoutException


def build_tools_config() -> AppConfig:
    return AppConfig.model_validate(
        {
            "http": {
                "default_timeout_seconds": 5,
                "verify_tls": True,
                "max_retries": 1,
            },
            "tools": {
                "web_search": {
                    "enabled": True,
                    "tool_name": "web_search",
                    "provider": "duckduckgo",
                    "region": "us-en",
                    "safe_search": "strict",
                    "max_results": 2,
                    "timeout_seconds": 9,
                }
            },
            "auth_profiles": {},
            "integrations": {
                "crm": {
                    "base_url": "https://api.example.com/v1",
                    "default_headers": {"Accept": "application/json"},
                    "endpoints": {
                        "submit_case": {
                            "tool_name": "submit_case",
                            "description": "Submit a CRM case for a customer.",
                            "method": "POST",
                            "path": "/customers/{customer_id}/cases",
                            "auth_profile": "none",
                            "request": {
                                "path_params": ["customer_id"],
                                "query_params": ["priority"],
                                "headers": ["X_Trace_Id"],
                                "json_body": True,
                            },
                        }
                    },
                }
            },
        }
    )


class FakeDDGS:
    last_init: dict[str, object] | None = None
    last_text_call: dict[str, object] | None = None

    def __init__(self, *, timeout: int, verify: bool) -> None:
        FakeDDGS.last_init = {"timeout": timeout, "verify": verify}

    def __enter__(self) -> FakeDDGS:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def text(
        self,
        keywords: str,
        *,
        region: str,
        safesearch: str,
        max_results: int,
    ) -> list[dict[str, str]]:
        FakeDDGS.last_text_call = {
            "keywords": keywords,
            "region": region,
            "safesearch": safesearch,
            "max_results": max_results,
        }
        return [
            {
                "title": "Result 1",
                "href": "https://example.com/1",
                "body": "Snippet 1",
            },
            {
                "title": "Result 2",
                "href": "https://example.com/2",
                "body": "Snippet 2",
            },
        ]


class TimeoutDDGS:
    def __init__(self, *, timeout: int, verify: bool) -> None:
        self.timeout = timeout
        self.verify = verify

    def __enter__(self) -> TimeoutDDGS:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def text(
        self,
        keywords: str,
        *,
        region: str,
        safesearch: str,
        max_results: int,
    ) -> list[dict[str, str]]:
        raise TimeoutException("timed out")


@pytest.mark.asyncio
async def test_web_search_tool_uses_configured_settings() -> None:
    config = build_tools_config()
    tool = build_web_search_tool(
        config.tools.web_search,
        config.http,
        ddgs_factory=FakeDDGS,
    )

    result = await tool.handler(query="copilot")

    assert result.ok is True
    assert result.integration == "duckduckgo"
    assert result.data["results"][0]["url"] == "https://example.com/1"
    assert result.meta["safe_search"] == "strict"
    assert result.meta["result_count"] == 2
    assert FakeDDGS.last_init == {"timeout": 9, "verify": True}
    assert FakeDDGS.last_text_call == {
        "keywords": "copilot",
        "region": "us-en",
        "safesearch": "on",
        "max_results": 2,
    }


@pytest.mark.asyncio
async def test_web_search_tool_returns_structured_timeout_errors() -> None:
    config = build_tools_config()
    tool = build_web_search_tool(
        config.tools.web_search,
        config.http,
        ddgs_factory=TimeoutDDGS,
    )

    result = await tool.handler(query="copilot")

    assert result.ok is False
    assert result.error is not None
    assert result.error.type == "timeout_error"
    assert result.error.details == {
        "query": "copilot",
        "reason": "timed out",
    }


@respx.mock
@pytest.mark.asyncio
async def test_rest_endpoint_tool_maps_path_query_headers_and_body() -> None:
    config = build_tools_config()
    registry = AuthRegistry(config, environment={})
    rest_client = RestClient(http_config=config.http, auth_registry=registry)
    tool = build_rest_endpoint_tools(config, rest_client=rest_client)[0]
    route = respx.post(
        "https://api.example.com/v1/customers/customer-123/cases"
    ).mock(return_value=httpx.Response(201, json={"case_id": "case-9"}))

    result = await tool.handler(
        customer_id="customer-123",
        priority="high",
        headers={"X_Trace_Id": "trace-1"},
        body={"summary": "Need assistance"},
    )

    await rest_client.aclose()

    assert result.ok is True
    assert result.status_code == 201
    assert result.data == {"case_id": "case-9"}
    assert route.called is True
    request = route.calls.last.request
    assert request.url.params["priority"] == "high"
    assert request.headers["X_Trace_Id"] == "trace-1"
    assert request.headers["Accept"] == "application/json"
    assert request.content == b'{"summary":"Need assistance"}'


@respx.mock
@pytest.mark.asyncio
async def test_rest_endpoint_tool_returns_structured_http_failures() -> None:
    config = build_tools_config()
    registry = AuthRegistry(config, environment={})
    rest_client = RestClient(http_config=config.http, auth_registry=registry)
    tool = build_rest_endpoint_tools(config, rest_client=rest_client)[0]
    respx.post("https://api.example.com/v1/customers/customer-123/cases").mock(
        return_value=httpx.Response(502, json={"error": "bad_gateway"})
    )

    result = await tool.handler(
        customer_id="customer-123",
        body={"summary": "Need assistance"},
    )

    await rest_client.aclose()

    assert result.ok is False
    assert result.error is not None
    assert result.error.type == "http_error"
    assert result.error.details["response_body"] == {"error": "bad_gateway"}


@pytest.mark.asyncio
async def test_rest_endpoint_tool_rejects_unconfigured_headers() -> None:
    config = build_tools_config()
    registry = AuthRegistry(config, environment={})
    rest_client = RestClient(http_config=config.http, auth_registry=registry)
    tool = build_rest_endpoint_tools(config, rest_client=rest_client)[0]

    result = await tool.handler(
        customer_id="customer-123",
        headers={"X-Other": "nope"},
    )

    await rest_client.aclose()

    assert result.ok is False
    assert result.error is not None
    assert result.error.type == "validation_error"
    assert result.error.details["unexpected_headers"] == ["X-Other"]


def test_register_tools_populates_fastmcp_catalog() -> None:
    config = build_tools_config()
    server = build_server(config)

    register_tools_with_environment(server, config, environment={})
    tools = asyncio.run(server._local_provider.list_tools())

    assert {tool.name for tool in tools} == {"web_search", "submit_case"}