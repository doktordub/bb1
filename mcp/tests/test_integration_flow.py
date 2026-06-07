from __future__ import annotations

from pathlib import Path
import textwrap

import httpx
import pytest
import respx

from mcp.app import create_app
from mcp.tools import web_search as web_search_module


def write_config(tmp_path: Path, content: str) -> Path:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(textwrap.dedent(content).strip() + "\n", encoding="utf-8")
    return config_path


class FakeDDGS:
    def __init__(self, *, timeout: int, verify: bool) -> None:
        self.timeout = timeout
        self.verify = verify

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
        return [
            {
                "title": f"Search result for {keywords}",
                "href": "https://example.com/search-result",
                "body": f"region={region}; safesearch={safesearch}; max_results={max_results}",
            }
        ]


@respx.mock
@pytest.mark.asyncio
async def test_fastmcp_integration_flow_discovers_and_invokes_registered_tools(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_path = write_config(
        tmp_path,
        """
        server:
          strict_startup: true

        http:
          default_timeout_seconds: 5
          verify_tls: true
          max_retries: 1

        tools:
          web_search:
            enabled: true
            tool_name: web_search
            provider: duckduckgo
            region: us-en
            safe_search: strict
            max_results: 1
            timeout_seconds: 3

        integrations:
          crm:
            base_url: https://api.example.com/v1
            default_headers:
              Accept: application/json
            endpoints:
              customer_lookup:
                tool_name: get_customer_profile
                description: Lookup a customer profile.
                method: GET
                path: /customers/{customer_id}
                auth_profile: none
                request:
                  path_params:
                    - customer_id
        """,
    )
    monkeypatch.setattr(web_search_module, "DDGS", FakeDDGS)

    server, state = create_app(config_path=config_path, environment={})
    runtime = getattr(server, "_bb1_runtime")

    try:
        tools = {
            tool.name: tool
            for tool in await server._local_provider.list_tools()
        }

        assert state.health.status == "ready"
        assert set(tools) == {"web_search", "get_customer_profile"}
        assert state.health.published_tools == ["web_search", "get_customer_profile"]

        route = respx.get("https://api.example.com/v1/customers/customer-123").mock(
            return_value=httpx.Response(
                200,
                json={"customer_id": "customer-123", "name": "Ada"},
            )
        )

        web_search_result = await tools["web_search"].fn(query="copilot")
        rest_result = await tools["get_customer_profile"].fn(customer_id="customer-123")

        assert web_search_result.ok is True
        assert web_search_result.data == {
            "query": "copilot",
            "results": [
                {
                    "rank": 1,
                    "title": "Search result for copilot",
                    "url": "https://example.com/search-result",
                    "snippet": "region=us-en; safesearch=on; max_results=1",
                }
            ],
        }
        assert rest_result.ok is True
        assert rest_result.data == {"customer_id": "customer-123", "name": "Ada"}
        assert route.called is True
    finally:
        await runtime.rest_client.aclose()