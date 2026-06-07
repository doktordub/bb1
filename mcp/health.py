from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from importlib.util import find_spec
import os
import re
from typing import Any, Literal

from .models import AppConfig, JwtAuthProfile, OAuth2AuthProfile, OAuthProfile

DiagnosticSeverity = Literal["info", "warning", "error"]
DependencyStatus = Literal["ready", "warning", "missing"]
StartupStatus = Literal["ready", "degraded", "failed"]

PATH_PARAMETER_PATTERN = re.compile(r"{([a-zA-Z_][a-zA-Z0-9_]*)}")


@dataclass(frozen=True, slots=True)
class StartupDiagnostic:
    code: str
    severity: DiagnosticSeverity
    message: str
    tool_name: str | None = None
    integration_name: str | None = None
    endpoint_name: str | None = None
    auth_profile: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "tool_name": self.tool_name,
            "integration_name": self.integration_name,
            "endpoint_name": self.endpoint_name,
            "auth_profile": self.auth_profile,
        }


@dataclass(frozen=True, slots=True)
class DisabledTool:
    tool_name: str
    reason: str
    integration_name: str | None = None
    endpoint_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "reason": self.reason,
            "integration_name": self.integration_name,
            "endpoint_name": self.endpoint_name,
        }


@dataclass(frozen=True, slots=True)
class DependencyState:
    name: str
    kind: Literal["package", "auth_profile"]
    status: DependencyStatus
    detail: str
    affected_tools: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "status": self.status,
            "detail": self.detail,
            "affected_tools": list(self.affected_tools),
        }


@dataclass(slots=True)
class StartupHealth:
    strict_startup: bool
    status: StartupStatus = "ready"
    diagnostics: list[StartupDiagnostic] = field(default_factory=list)
    disabled_tools: list[DisabledTool] = field(default_factory=list)
    dependency_state: list[DependencyState] = field(default_factory=list)
    published_tools: list[str] = field(default_factory=list)
    _disabled_tool_names: set[str] = field(default_factory=set, init=False, repr=False)
    _diagnostic_keys: set[tuple[str, str, str | None, str | None]] = field(
        default_factory=set,
        init=False,
        repr=False,
    )

    def add_diagnostic(
        self,
        *,
        code: str,
        severity: DiagnosticSeverity,
        message: str,
        tool_name: str | None = None,
        integration_name: str | None = None,
        endpoint_name: str | None = None,
        auth_profile: str | None = None,
    ) -> None:
        diagnostic_key = (code, message, tool_name, auth_profile)
        if diagnostic_key in self._diagnostic_keys:
            return

        self._diagnostic_keys.add(diagnostic_key)
        self.diagnostics.append(
            StartupDiagnostic(
                code=code,
                severity=severity,
                message=message,
                tool_name=tool_name,
                integration_name=integration_name,
                endpoint_name=endpoint_name,
                auth_profile=auth_profile,
            )
        )

    def disable_tool(
        self,
        *,
        tool_name: str,
        reason: str,
        integration_name: str | None = None,
        endpoint_name: str | None = None,
        code: str = "tool_disabled",
    ) -> None:
        if tool_name in self._disabled_tool_names:
            return

        self._disabled_tool_names.add(tool_name)
        self.disabled_tools.append(
            DisabledTool(
                tool_name=tool_name,
                reason=reason,
                integration_name=integration_name,
                endpoint_name=endpoint_name,
            )
        )
        self.add_diagnostic(
            code=code,
            severity="error",
            message=reason,
            tool_name=tool_name,
            integration_name=integration_name,
            endpoint_name=endpoint_name,
        )

    def add_dependency(
        self,
        *,
        name: str,
        kind: Literal["package", "auth_profile"],
        status: DependencyStatus,
        detail: str,
        affected_tools: list[str] | None = None,
    ) -> None:
        self.dependency_state.append(
            DependencyState(
                name=name,
                kind=kind,
                status=status,
                detail=detail,
                affected_tools=list(affected_tools or []),
            )
        )

    def publish_tool(self, tool_name: str) -> None:
        if tool_name in self.published_tools:
            return
        self.published_tools.append(tool_name)

    def is_tool_disabled(self, tool_name: str) -> bool:
        return tool_name in self._disabled_tool_names

    def finalize(self) -> "StartupHealth":
        if self.disabled_tools:
            self.status = "failed" if self.strict_startup else "degraded"
        else:
            self.status = "ready"
        return self

    @property
    def startup_failed(self) -> bool:
        return self.finalize().status == "failed"

    def failure_message(self) -> str:
        disabled_messages = [
            f"{item.tool_name}: {item.reason}" for item in self.disabled_tools
        ]
        if not disabled_messages:
            return "MCP startup failed."
        return "MCP startup failed because the following tools are invalid: " + "; ".join(
            disabled_messages
        )

    def to_log_payload(self) -> dict[str, Any]:
        self.finalize()
        return {
            "status": self.status,
            "strict_startup": self.strict_startup,
            "published_tools": list(self.published_tools),
            "disabled_tools": [item.to_dict() for item in self.disabled_tools],
            "dependency_state": [item.to_dict() for item in self.dependency_state],
            "diagnostics": [item.to_dict() for item in self.diagnostics],
        }


def assess_startup(
    config: AppConfig,
    *,
    environment: Mapping[str, str] | None = None,
) -> StartupHealth:
    env = dict(os.environ if environment is None else environment)
    health = StartupHealth(strict_startup=config.server.strict_startup)

    _record_web_search_dependency(config, health)
    _record_auth_dependencies(config, env, health)
    _record_config_diagnostics(config, health)
    return health.finalize()


def _record_web_search_dependency(config: AppConfig, health: StartupHealth) -> None:
    if not config.tools.web_search.enabled:
        return

    tool_name = config.tools.web_search.tool_name
    if find_spec("ddgs") is not None:
        health.add_dependency(
            name="ddgs",
            kind="package",
            status="ready",
            detail="ddgs import is available.",
            affected_tools=[tool_name],
        )
        return

    reason = (
        "Built-in web_search is disabled because the 'ddgs' package is "
        "not available in mcp/.venv."
    )
    health.add_dependency(
        name="ddgs",
        kind="package",
        status="missing",
        detail=reason,
        affected_tools=[tool_name],
    )
    health.disable_tool(tool_name=tool_name, reason=reason, code="missing_dependency")


def _record_auth_dependencies(
    config: AppConfig,
    environment: Mapping[str, str],
    health: StartupHealth,
) -> None:
    for profile_name, profile in config.auth_profiles.items():
        missing_variables = _missing_auth_variables(profile, environment)
        affected_tools = _affected_tool_names(config, profile_name)
        if missing_variables:
            detail = (
                f"Auth profile '{profile_name}' is missing environment variables: "
                f"{', '.join(missing_variables)}."
            )
            health.add_dependency(
                name=profile_name,
                kind="auth_profile",
                status="warning",
                detail=detail,
                affected_tools=affected_tools,
            )
            health.add_diagnostic(
                code="auth_dependency_warning",
                severity="warning",
                message=detail,
                auth_profile=profile_name,
            )
            continue

        health.add_dependency(
            name=profile_name,
            kind="auth_profile",
            status="ready",
            detail=f"Auth profile '{profile_name}' has all required environment variables.",
            affected_tools=affected_tools,
        )


def _record_config_diagnostics(config: AppConfig, health: StartupHealth) -> None:
    known_auth_profiles = set(config.auth_profiles)
    seen_tool_names: dict[str, tuple[str | None, str | None]] = {}

    if config.tools.web_search.enabled:
        seen_tool_names[config.tools.web_search.tool_name] = (None, None)

    for integration_name, integration in config.integrations.items():
        if not integration.enabled:
            continue

        for endpoint_name, endpoint in integration.endpoints.items():
            if not endpoint.enabled:
                continue

            previous_owner = seen_tool_names.get(endpoint.tool_name)
            if previous_owner is not None:
                owner_integration, owner_endpoint = previous_owner
                if owner_integration is None:
                    reason = (
                        f"Endpoint '{integration_name}.{endpoint_name}' reuses reserved tool name "
                        f"'{endpoint.tool_name}' from the built-in web_search capability."
                    )
                else:
                    reason = (
                        f"Endpoint '{integration_name}.{endpoint_name}' duplicates tool name "
                        f"'{endpoint.tool_name}', already used by '{owner_integration}.{owner_endpoint}'."
                    )
                health.disable_tool(
                    tool_name=endpoint.tool_name,
                    reason=reason,
                    integration_name=integration_name,
                    endpoint_name=endpoint_name,
                    code="duplicate_tool_name",
                )
            else:
                seen_tool_names[endpoint.tool_name] = (integration_name, endpoint_name)

            auth_profile = _resolve_auth_profile_name(
                integration_default=integration.default_auth_profile,
                endpoint_override=endpoint.auth_profile,
            )
            if auth_profile is not None and auth_profile not in known_auth_profiles:
                health.disable_tool(
                    tool_name=endpoint.tool_name,
                    reason=(
                        f"Endpoint '{integration_name}.{endpoint_name}' references unknown auth "
                        f"profile '{auth_profile}'."
                    ),
                    integration_name=integration_name,
                    endpoint_name=endpoint_name,
                    code="unknown_auth_profile",
                )

            _record_path_parameter_diagnostics(
                integration_name=integration_name,
                endpoint_name=endpoint_name,
                tool_name=endpoint.tool_name,
                path=endpoint.path,
                declared_path_params=endpoint.request.path_params,
                health=health,
            )


def _record_path_parameter_diagnostics(
    *,
    integration_name: str,
    endpoint_name: str,
    tool_name: str,
    path: str,
    declared_path_params: list[str],
    health: StartupHealth,
) -> None:
    referenced_params = set(PATH_PARAMETER_PATTERN.findall(path))
    declared_params = set(declared_path_params)

    missing_params = sorted(referenced_params - declared_params)
    extra_params = sorted(declared_params - referenced_params)

    if missing_params:
        health.disable_tool(
            tool_name=tool_name,
            reason=(
                f"Endpoint '{integration_name}.{endpoint_name}' path placeholders "
                f"{missing_params} must also be listed in request.path_params."
            ),
            integration_name=integration_name,
            endpoint_name=endpoint_name,
            code="missing_path_params",
        )

    if extra_params:
        health.disable_tool(
            tool_name=tool_name,
            reason=(
                f"Endpoint '{integration_name}.{endpoint_name}' request.path_params "
                f"{extra_params} do not exist in the endpoint path template."
            ),
            integration_name=integration_name,
            endpoint_name=endpoint_name,
            code="extra_path_params",
        )


def _missing_auth_variables(
    profile: JwtAuthProfile | OAuthProfile | OAuth2AuthProfile,
    environment: Mapping[str, str],
) -> list[str]:
    required_variables: list[str] = []

    if isinstance(profile, JwtAuthProfile):
        if profile.mode == "bearer" and profile.token_env:
            required_variables.append(profile.token_env)
        if profile.mode == "assertion" and profile.key_env:
            required_variables.append(profile.key_env)
    elif isinstance(profile, OAuthProfile):
        required_variables.extend(
            [
                profile.consumer_key_env,
                profile.consumer_secret_env,
                profile.access_token_env,
                profile.token_secret_env,
            ]
        )
    elif isinstance(profile, OAuth2AuthProfile):
        required_variables.extend([profile.client_id_env, profile.client_secret_env])
        if profile.grant_type == "refresh_token" and profile.refresh_token_env:
            required_variables.append(profile.refresh_token_env)

    return [
        variable_name
        for variable_name in required_variables
        if not environment.get(variable_name)
    ]


def _affected_tool_names(config: AppConfig, profile_name: str) -> list[str]:
    affected_tools: list[str] = []

    for integration in config.integrations.values():
        if not integration.enabled:
            continue

        for endpoint in integration.endpoints.values():
            if not endpoint.enabled:
                continue

            if _resolve_auth_profile_name(
                integration_default=integration.default_auth_profile,
                endpoint_override=endpoint.auth_profile,
            ) == profile_name:
                affected_tools.append(endpoint.tool_name)

    return sorted(set(affected_tools))


def _resolve_auth_profile_name(
    *,
    integration_default: str | None,
    endpoint_override: str | None,
) -> str | None:
    if endpoint_override == "none":
        return None
    if endpoint_override is not None:
        return endpoint_override
    return integration_default


__all__ = [
    "DependencyState",
    "DisabledTool",
    "StartupDiagnostic",
    "StartupHealth",
    "assess_startup",
]