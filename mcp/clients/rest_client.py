from __future__ import annotations

from collections.abc import Mapping
import logging
import time
from typing import Any

import httpx

from ..auth import AuthError, AuthRegistry, ResolvedAuth, redact_data, redact_mapping
from ..models import EndpointConfig, HttpConfig, IntegrationConfig, ToolResult

RETRYABLE_STATUS_CODES = frozenset({429, 502, 503, 504})
RETRYABLE_EXCEPTIONS = (
    httpx.TimeoutException,
    httpx.ConnectError,
    httpx.ReadError,
    httpx.WriteError,
    httpx.RemoteProtocolError,
)


class RestClient:
    def __init__(
        self,
        *,
        http_config: HttpConfig,
        auth_registry: AuthRegistry,
        logger: logging.Logger | None = None,
    ) -> None:
        self._http_config = http_config
        self._auth_registry = auth_registry
        self._logger = logger or logging.getLogger(__name__)
        self._clients: dict[bool, httpx.AsyncClient] = {}

    async def aclose(self) -> None:
        for client in self._clients.values():
            await client.aclose()
        self._clients.clear()

    async def execute_endpoint(
        self,
        *,
        integration_name: str,
        integration: IntegrationConfig,
        endpoint_name: str,
        endpoint: EndpointConfig,
        path: str,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: Any = None,
        content: Any = None,
    ) -> ToolResult:
        resolved_auth = self._auth_registry.resolve(
            integration_name=integration_name,
            endpoint_name=endpoint_name,
            integration=integration,
            endpoint=endpoint,
        )
        merged_headers = dict(integration.default_headers)
        if headers:
            merged_headers.update({key: str(value) for key, value in headers.items()})

        return await self.execute(
            tool_name=endpoint.tool_name,
            integration_name=integration_name,
            endpoint_name=endpoint_name,
            method=endpoint.method,
            url=self.build_url(integration.base_url, path),
            headers=merged_headers,
            params=params,
            json_body=json_body,
            content=content,
            auth=resolved_auth,
            timeout_seconds=integration.timeout_seconds or self._http_config.default_timeout_seconds,
            verify_tls=(
                self._http_config.verify_tls
                if integration.verify_tls is None
                else integration.verify_tls
            ),
        )

    async def execute(
        self,
        *,
        tool_name: str,
        integration_name: str,
        endpoint_name: str,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, Any] | None = None,
        json_body: Any = None,
        content: Any = None,
        auth: ResolvedAuth | None = None,
        timeout_seconds: int | None = None,
        verify_tls: bool | None = None,
    ) -> ToolResult:
        resolved_auth = auth or ResolvedAuth(profile_name=None, auth_mode="none")
        request_headers = dict(headers or {})
        timeout = httpx.Timeout(timeout_seconds or self._http_config.default_timeout_seconds)
        use_tls_verification = self._http_config.verify_tls if verify_tls is None else verify_tls
        max_attempts = self._http_config.max_retries + 1

        try:
            request_headers.update(await resolved_auth.get_headers())
            httpx_auth = await resolved_auth.get_httpx_auth()
        except AuthError as exc:
            return self._auth_failure_result(
                tool_name=tool_name,
                integration_name=integration_name,
                endpoint_name=endpoint_name,
                auth_mode=resolved_auth.auth_mode,
                error=exc,
            )

        client = self._get_client(use_tls_verification)
        started = time.perf_counter()

        for attempt_count in range(1, max_attempts + 1):
            try:
                response = await client.request(
                    method,
                    url,
                    headers=dict(request_headers),
                    params=params,
                    json=json_body,
                    content=content,
                    timeout=timeout,
                    auth=httpx_auth,
                )
            except RETRYABLE_EXCEPTIONS as exc:
                if attempt_count < max_attempts:
                    continue

                result = ToolResult.failure(
                    tool=tool_name,
                    integration=integration_name,
                    endpoint=endpoint_name,
                    status_code=None,
                    error_type=self._error_type_for_exception(exc),
                    message=self._message_for_exception(exc),
                    details={
                        "request_headers": redact_mapping(request_headers),
                        "url": url,
                    },
                    meta=self._build_meta(
                        auth_mode=resolved_auth.auth_mode,
                        duration_ms=self._duration_ms(started),
                        attempt_count=attempt_count,
                    ),
                )
                self._log_result(result, method=method, url=url)
                return result
            except httpx.HTTPError as exc:
                result = ToolResult.failure(
                    tool=tool_name,
                    integration=integration_name,
                    endpoint=endpoint_name,
                    status_code=None,
                    error_type="network_error",
                    message="Downstream request failed.",
                    details={
                        "request_headers": redact_mapping(request_headers),
                        "url": url,
                        "reason": str(exc),
                    },
                    meta=self._build_meta(
                        auth_mode=resolved_auth.auth_mode,
                        duration_ms=self._duration_ms(started),
                        attempt_count=attempt_count,
                    ),
                )
                self._log_result(result, method=method, url=url)
                return result

            if response.status_code in RETRYABLE_STATUS_CODES and attempt_count < max_attempts:
                continue

            duration_ms = self._duration_ms(started)
            if response.is_success:
                result = ToolResult.success(
                    tool=tool_name,
                    integration=integration_name,
                    endpoint=endpoint_name,
                    status_code=response.status_code,
                    data=self._decode_success_payload(response),
                    meta=self._build_meta(
                        auth_mode=resolved_auth.auth_mode,
                        duration_ms=duration_ms,
                        attempt_count=attempt_count,
                    ),
                )
                self._log_result(result, method=method, url=url)
                return result

            result = ToolResult.failure(
                tool=tool_name,
                integration=integration_name,
                endpoint=endpoint_name,
                status_code=response.status_code,
                error_type=self._error_type_for_status(
                    status_code=response.status_code,
                    auth_mode=resolved_auth.auth_mode,
                ),
                message=f"Downstream API returned HTTP {response.status_code}.",
                details=self._build_response_error_details(
                    response=response,
                    request_headers=request_headers,
                ),
                meta=self._build_meta(
                    auth_mode=resolved_auth.auth_mode,
                    duration_ms=duration_ms,
                    attempt_count=attempt_count,
                ),
            )
            self._log_result(result, method=method, url=url)
            return result

        raise RuntimeError("REST client exhausted its request loop unexpectedly.")

    @staticmethod
    def build_url(base_url: str, path: str) -> str:
        return f"{base_url.rstrip('/')}/{path.lstrip('/')}"

    def _get_client(self, verify_tls: bool) -> httpx.AsyncClient:
        client = self._clients.get(verify_tls)
        if client is None:
            client = httpx.AsyncClient(verify=verify_tls, follow_redirects=True)
            self._clients[verify_tls] = client
        return client

    def _auth_failure_result(
        self,
        *,
        tool_name: str,
        integration_name: str,
        endpoint_name: str,
        auth_mode: str,
        error: AuthError,
    ) -> ToolResult:
        result = ToolResult.failure(
            tool=tool_name,
            integration=integration_name,
            endpoint=endpoint_name,
            status_code=None,
            error_type=error.error_type,
            message=str(error),
            details=redact_data(error.details),
            meta=self._build_meta(
                auth_mode=auth_mode,
                duration_ms=0,
                attempt_count=0,
            ),
        )
        self._log_result(result, method="AUTH", url=integration_name)
        return result

    def _build_response_error_details(
        self,
        *,
        response: httpx.Response,
        request_headers: Mapping[str, str],
    ) -> dict[str, Any]:
        details: dict[str, Any] = {
            "request_headers": redact_mapping(request_headers),
            "response_headers": redact_mapping(dict(response.headers)),
        }
        payload = self._decode_error_payload(response)
        if payload is not None:
            details["response_body"] = redact_data(payload)
        return details

    @staticmethod
    def _decode_success_payload(response: httpx.Response) -> Any:
        if not response.content:
            return None

        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                return response.json()
            except ValueError:
                return response.text

        return response.text

    @staticmethod
    def _decode_error_payload(response: httpx.Response) -> Any:
        if not response.content:
            return None

        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                return response.json()
            except ValueError:
                return response.text[:1000]

        return response.text[:1000]

    @staticmethod
    def _build_meta(*, auth_mode: str, duration_ms: int, attempt_count: int) -> dict[str, Any]:
        return {
            "auth_mode": auth_mode,
            "duration_ms": duration_ms,
            "attempt_count": attempt_count,
        }

    @staticmethod
    def _duration_ms(started: float) -> int:
        return int((time.perf_counter() - started) * 1000)

    @staticmethod
    def _error_type_for_status(*, status_code: int, auth_mode: str) -> str:
        if status_code in {401, 403} and auth_mode != "none":
            return "auth_error"
        if status_code == 408:
            return "timeout_error"
        return "http_error"

    @staticmethod
    def _error_type_for_exception(exc: Exception) -> str:
        if isinstance(exc, httpx.TimeoutException):
            return "timeout_error"
        return "network_error"

    @staticmethod
    def _message_for_exception(exc: Exception) -> str:
        if isinstance(exc, httpx.TimeoutException):
            return "Downstream request timed out."
        return "Downstream request failed before a response was received."

    def _log_result(self, result: ToolResult, *, method: str, url: str) -> None:
        payload = {
            "ok": result.ok,
            "tool": result.tool,
            "integration": result.integration,
            "endpoint": result.endpoint,
            "status_code": result.status_code,
            "error_type": None if result.error is None else result.error.type,
            "method": method,
            "url": url,
            "meta": result.meta,
        }
        log_method = self._logger.info if result.ok else self._logger.warning
        log_method("mcp_rest_request %s", redact_data(payload))


__all__ = ["RestClient"]