from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from backend.agent.capability_cache import CapabilityCache
from backend.agent.mcp_gateway import McpGatewayError
from backend.app import create_app
from backend.configuration import AppConfig
from backend.container import build_container
from backend.models.domain import ComponentHealth, HealthState, McpCapability


class _ConnectedMcpTool:
    is_connected = True


class _RecordingMcpGateway:
    def __init__(
        self,
        capability_cache: CapabilityCache,
        *,
        capabilities: list[McpCapability] | None = None,
        error: str | None = None,
    ) -> None:
        self.capability_cache = capability_cache
        self.capabilities = capabilities or []
        self.error = error
        self.tool = _ConnectedMcpTool() if error is None else None
        self.startup_calls = 0
        self.close_calls = 0

    async def startup(self) -> ComponentHealth:
        self.startup_calls += 1
        if self.error is not None:
            raise McpGatewayError(self.error)

        self.capability_cache.replace(self.capabilities)
        capability_count = len(self.capabilities)
        capability_label = "capability" if capability_count == 1 else "capabilities"
        return ComponentHealth(
            state=HealthState.READY,
            detail=f"Loaded {capability_count} cached {capability_label}.",
        )

    async def aclose(self) -> None:
        self.close_calls += 1


class Phase4RouteTests(unittest.TestCase):
    def _create_client(
        self,
        *,
        capabilities: list[McpCapability] | None = None,
        error: str | None = None,
    ) -> tuple[TestClient, _RecordingMcpGateway]:
        gateways: list[_RecordingMcpGateway] = []

        def container_factory(config: AppConfig, config_path):
            return build_container(
                config,
                config_path,
                mcp_gateway_factory=lambda _config, capability_cache: gateways.append(
                    _RecordingMcpGateway(
                        capability_cache,
                        capabilities=capabilities,
                        error=error,
                    )
                ) or gateways[-1],
            )

        client_context = TestClient(create_app(container_factory=container_factory))
        client = client_context.__enter__()
        self.addCleanup(client_context.__exit__, None, None, None)
        return client, gateways[0]

    def test_capabilities_route_returns_cached_startup_snapshot(self) -> None:
        client, gateway = self._create_client(
            capabilities=[
                McpCapability(
                    name="bb1_weather",
                    description="Look up weather data.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "city": {"type": "string", "description": "City name"}
                        },
                        "required": ["city"],
                    },
                )
            ]
        )

        status_response = client.get("/status")
        self.assertEqual(status_response.status_code, 200)
        status_payload = status_response.json()
        self.assertEqual(status_payload["status"], "ready")
        self.assertEqual(status_payload["mcp"]["state"], "ready")

        first_capabilities_response = client.get("/mcp/capabilities")
        second_capabilities_response = client.get("/mcp/capabilities")
        self.assertEqual(first_capabilities_response.status_code, 200)
        self.assertEqual(second_capabilities_response.status_code, 200)
        self.assertEqual(gateway.startup_calls, 1)

        payload = first_capabilities_response.json()
        self.assertIsNotNone(payload["updated_at"])
        self.assertEqual(
            payload["capabilities"],
            [
                {
                    "name": "bb1_weather",
                    "description": "Look up weather data.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "city": {"type": "string", "description": "City name"}
                        },
                        "required": ["city"],
                    },
                }
            ],
        )

    def test_mcp_startup_failure_degrades_status_without_route_discovery(self) -> None:
        client, gateway = self._create_client(
            error="MCP capability discovery failed for 'http://127.0.0.1:9000/mcp': connection refused",
        )

        status_response = client.get("/status")
        self.assertEqual(status_response.status_code, 200)
        status_payload = status_response.json()
        self.assertEqual(status_payload["status"], "degraded")
        self.assertEqual(status_payload["mcp"]["state"], "degraded")
        self.assertIn("connection refused", status_payload["mcp"]["detail"])

        capabilities_response = client.get("/mcp/capabilities")
        self.assertEqual(capabilities_response.status_code, 200)
        self.assertEqual(gateway.startup_calls, 1)
        self.assertEqual(
            capabilities_response.json(),
            {
                "capabilities": [],
                "updated_at": None,
            },
        )