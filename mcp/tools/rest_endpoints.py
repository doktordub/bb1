from __future__ import annotations

import inspect
from collections.abc import Mapping
from typing import Annotated, Any
from urllib.parse import quote

from pydantic import Field

from ..clients import RestClient
from ..models import AppConfig, EndpointConfig, IntegrationConfig, ToolResult
from . import RegisteredTool

JsonBody = dict[str, Any] | list[Any] | str | int | float | bool | None


def build_rest_endpoint_tools(
    config: AppConfig,
    *,
    rest_client: RestClient,
) -> list[RegisteredTool]:
    tools: list[RegisteredTool] = []

    for integration_name, integration in config.integrations.items():
        if not integration.enabled:
            continue

        for endpoint_name, endpoint in integration.endpoints.items():
            if not endpoint.enabled:
                continue

            tools.append(
                build_rest_endpoint_tool(
                    integration_name=integration_name,
                    integration=integration,
                    endpoint_name=endpoint_name,
                    endpoint=endpoint,
                    rest_client=rest_client,
                )
            )

    return tools


def build_rest_endpoint_tool(
    *,
    integration_name: str,
    integration: IntegrationConfig,
    endpoint_name: str,
    endpoint: EndpointConfig,
    rest_client: RestClient,
) -> RegisteredTool:
    signature, annotations = _build_signature(
        integration_name=integration_name,
        endpoint_name=endpoint_name,
        endpoint=endpoint,
    )

    async def endpoint_handler(**tool_kwargs: Any) -> ToolResult:
        return await _invoke_endpoint(
            integration_name=integration_name,
            integration=integration,
            endpoint_name=endpoint_name,
            endpoint=endpoint,
            rest_client=rest_client,
            tool_kwargs=tool_kwargs,
        )

    endpoint_handler.__name__ = _safe_function_name(endpoint.tool_name)
    endpoint_handler.__doc__ = _build_docstring(endpoint)
    endpoint_handler.__signature__ = signature  # type: ignore[attr-defined]
    endpoint_handler.__annotations__ = annotations

    return RegisteredTool(
        name=endpoint.tool_name,
        description=endpoint.description,
        handler=endpoint_handler,
    )


def _build_signature(
    *,
    integration_name: str,
    endpoint_name: str,
    endpoint: EndpointConfig,
) -> tuple[inspect.Signature, dict[str, Any]]:
    parameters: list[inspect.Parameter] = []
    annotations: dict[str, Any] = {"return": ToolResult}
    seen_names: set[str] = set()

    for path_param in endpoint.request.path_params:
        _validate_parameter_name(
            candidate=path_param,
            seen_names=seen_names,
            integration_name=integration_name,
            endpoint_name=endpoint_name,
        )
        annotation = Annotated[
            str,
            Field(description=f"Path parameter '{path_param}'."),
        ]
        parameters.append(
            inspect.Parameter(
                path_param,
                inspect.Parameter.KEYWORD_ONLY,
                annotation=annotation,
            )
        )
        annotations[path_param] = annotation

    for query_param in endpoint.request.query_params:
        _validate_parameter_name(
            candidate=query_param,
            seen_names=seen_names,
            integration_name=integration_name,
            endpoint_name=endpoint_name,
        )
        annotation = Annotated[
            str | None,
            Field(description=f"Optional query parameter '{query_param}'."),
        ]
        parameters.append(
            inspect.Parameter(
                query_param,
                inspect.Parameter.KEYWORD_ONLY,
                default=None,
                annotation=annotation,
            )
        )
        annotations[query_param] = annotation

    if endpoint.request.headers:
        _validate_parameter_name(
            candidate="headers",
            seen_names=seen_names,
            integration_name=integration_name,
            endpoint_name=endpoint_name,
        )
        allowed_headers = ", ".join(endpoint.request.headers)
        annotation = Annotated[
            dict[str, str] | None,
            Field(description=f"Optional outbound headers. Allowed keys: {allowed_headers}."),
        ]
        parameters.append(
            inspect.Parameter(
                "headers",
                inspect.Parameter.KEYWORD_ONLY,
                default=None,
                annotation=annotation,
            )
        )
        annotations["headers"] = annotation

    if endpoint.request.json_body:
        _validate_parameter_name(
            candidate="body",
            seen_names=seen_names,
            integration_name=integration_name,
            endpoint_name=endpoint_name,
        )
        annotation = Annotated[
            JsonBody,
            Field(description="JSON request body for this endpoint."),
        ]
        parameters.append(
            inspect.Parameter(
                "body",
                inspect.Parameter.KEYWORD_ONLY,
                default=None,
                annotation=annotation,
            )
        )
        annotations["body"] = annotation

    return inspect.Signature(parameters, return_annotation=ToolResult), annotations


async def _invoke_endpoint(
    *,
    integration_name: str,
    integration: IntegrationConfig,
    endpoint_name: str,
    endpoint: EndpointConfig,
    rest_client: RestClient,
    tool_kwargs: Mapping[str, Any],
) -> ToolResult:
    try:
        path = _render_path(endpoint.path, endpoint.request.path_params, tool_kwargs)
    except KeyError as exc:
        return _validation_failure(
            tool_name=endpoint.tool_name,
            integration_name=integration_name,
            endpoint_name=endpoint_name,
            message=f"Missing required path parameter '{exc.args[0]}'.",
        )

    headers_result = _extract_headers(
        tool_name=endpoint.tool_name,
        integration_name=integration_name,
        endpoint_name=endpoint_name,
        endpoint=endpoint,
        tool_kwargs=tool_kwargs,
    )
    if isinstance(headers_result, ToolResult):
        return headers_result

    params = {
        query_param: tool_kwargs[query_param]
        for query_param in endpoint.request.query_params
        if tool_kwargs.get(query_param) is not None
    }
    json_body = tool_kwargs.get("body") if endpoint.request.json_body else None

    return await rest_client.execute_endpoint(
        integration_name=integration_name,
        integration=integration,
        endpoint_name=endpoint_name,
        endpoint=endpoint,
        path=path,
        params=params or None,
        headers=headers_result,
        json_body=json_body,
    )


def _extract_headers(
    *,
    tool_name: str,
    integration_name: str,
    endpoint_name: str,
    endpoint: EndpointConfig,
    tool_kwargs: Mapping[str, Any],
) -> dict[str, str] | ToolResult | None:
    if not endpoint.request.headers:
        return None

    headers = tool_kwargs.get("headers")
    if headers is None:
        return None
    if not isinstance(headers, Mapping):
        return _validation_failure(
            tool_name=tool_name,
            integration_name=integration_name,
            endpoint_name=endpoint_name,
            message="headers must be provided as a mapping of header names to values.",
        )

    normalized_headers = {str(key): str(value) for key, value in headers.items()}
    allowed_headers = set(endpoint.request.headers)
    unexpected_headers = sorted(set(normalized_headers) - allowed_headers)
    if unexpected_headers:
        return _validation_failure(
            tool_name=tool_name,
            integration_name=integration_name,
            endpoint_name=endpoint_name,
            message="headers included unsupported keys.",
            details={
                "unexpected_headers": unexpected_headers,
                "allowed_headers": sorted(allowed_headers),
            },
        )

    return normalized_headers


def _render_path(
    path_template: str,
    path_params: list[str],
    tool_kwargs: Mapping[str, Any],
) -> str:
    path = path_template
    for path_param in path_params:
        value = tool_kwargs[path_param]
        path = path.replace("{" + path_param + "}", quote(str(value), safe=""))
    return path


def _validation_failure(
    *,
    tool_name: str,
    integration_name: str,
    endpoint_name: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> ToolResult:
    return ToolResult.failure(
        tool=tool_name,
        integration=integration_name,
        endpoint=endpoint_name,
        status_code=None,
        error_type="validation_error",
        message=message,
        details=details,
        meta={
            "duration_ms": 0,
            "attempt_count": 0,
        },
    )


def _validate_parameter_name(
    *,
    candidate: str,
    seen_names: set[str],
    integration_name: str,
    endpoint_name: str,
) -> None:
    if not candidate.isidentifier():
        raise ValueError(
            f"Endpoint '{integration_name}.{endpoint_name}' parameter name '{candidate}' "
            "must be a valid Python identifier for MCP tool generation."
        )
    if candidate in seen_names:
        raise ValueError(
            f"Endpoint '{integration_name}.{endpoint_name}' reuses parameter name "
            f"'{candidate}' across its request definition."
        )
    seen_names.add(candidate)


def _safe_function_name(tool_name: str) -> str:
    return tool_name.replace("-", "_")


def _build_docstring(endpoint: EndpointConfig) -> str:
    details = [endpoint.description]
    if endpoint.request.path_params:
        details.append(f"Path params: {', '.join(endpoint.request.path_params)}.")
    if endpoint.request.query_params:
        details.append(f"Query params: {', '.join(endpoint.request.query_params)}.")
    if endpoint.request.headers:
        details.append(f"Allowed headers: {', '.join(endpoint.request.headers)}.")
    if endpoint.request.json_body:
        details.append("Provide a JSON request body via the body argument.")
    return "\n\n".join(details)


__all__ = ["build_rest_endpoint_tool", "build_rest_endpoint_tools"]