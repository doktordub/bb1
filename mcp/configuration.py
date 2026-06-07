from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import os
from pathlib import Path
import re
import sys
from typing import Any

import yaml

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from mcp.models import AppConfig
else:
    from .models import AppConfig

CONFIG_PATH_ENV = "BB1_MCP_CONFIG"
CONFIG_OVERRIDE_PREFIX = "BB1_MCP__"
PATH_PARAMETER_PATTERN = re.compile(r"{([a-zA-Z_][a-zA-Z0-9_]*)}")


class ConfigurationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class LoadedConfig:
    config_path: Path
    config: AppConfig


def default_config_path() -> Path:
    return Path(__file__).resolve().with_name("config.yaml")


def resolve_config_path(
    config_path: Path | str | None = None,
    environment: Mapping[str, str] | None = None,
) -> Path:
    env = environment or os.environ
    candidate = config_path or env.get(CONFIG_PATH_ENV) or default_config_path()
    return Path(candidate).expanduser().resolve()


def load_settings(
    *,
    config_path: Path | str | None = None,
    environment: Mapping[str, str] | None = None,
) -> LoadedConfig:
    env = dict(os.environ if environment is None else environment)
    resolved_path = resolve_config_path(config_path, env)
    config = load_config(config_path=resolved_path, environment=env)
    return LoadedConfig(config_path=resolved_path, config=config)


def load_config(
    *,
    config_path: Path | str | None = None,
    environment: Mapping[str, str] | None = None,
) -> AppConfig:
    env = dict(os.environ if environment is None else environment)
    resolved_path = resolve_config_path(config_path, env)
    raw_config = load_raw_config(resolved_path)
    environment_overrides = collect_environment_overrides(env)
    merged_config = deep_merge(raw_config, environment_overrides)
    return AppConfig.model_validate(merged_config)


def load_raw_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        raise ConfigurationError(f"MCP config file does not exist: {config_path}")

    with config_path.open("r", encoding="utf-8") as config_file:
        raw_config = yaml.safe_load(config_file) or {}

    if not isinstance(raw_config, dict):
        raise ConfigurationError("MCP config root must be a YAML mapping.")

    return raw_config


def collect_environment_overrides(environment: Mapping[str, str]) -> dict[str, Any]:
    overrides: dict[str, Any] = {}

    for key, raw_value in environment.items():
        if not key.startswith(CONFIG_OVERRIDE_PREFIX):
            continue

        key_path = [part.lower() for part in key[len(CONFIG_OVERRIDE_PREFIX) :].split("__") if part]
        if not key_path:
            continue

        value = yaml.safe_load(raw_value)
        assign_nested_value(overrides, key_path, value)

    return overrides


def assign_nested_value(target: dict[str, Any], key_path: list[str], value: Any) -> None:
    cursor = target
    for part in key_path[:-1]:
        next_value = cursor.get(part)
        if not isinstance(next_value, dict):
            next_value = {}
            cursor[part] = next_value
        cursor = next_value
    cursor[key_path[-1]] = value


def deep_merge(base: Any, overrides: Any) -> Any:
    if isinstance(base, dict) and isinstance(overrides, dict):
        merged = {key: value for key, value in base.items()}
        for key, value in overrides.items():
            merged[key] = deep_merge(merged.get(key), value)
        return merged
    return overrides if overrides is not None else base


def validate_config(config: AppConfig) -> None:
    errors: list[str] = []
    known_auth_profiles = set(config.auth_profiles)
    seen_tool_names: set[str] = set()

    if config.tools.web_search.enabled:
        seen_tool_names.add(config.tools.web_search.tool_name)

    for integration_name, integration in config.integrations.items():
        if not integration.enabled:
            continue

        default_auth_profile = integration.default_auth_profile
        if default_auth_profile and default_auth_profile not in known_auth_profiles:
            errors.append(
                f"Integration '{integration_name}' references unknown auth profile "
                f"'{default_auth_profile}'."
            )

        for endpoint_name, endpoint in integration.endpoints.items():
            if not endpoint.enabled:
                continue

            tool_name = endpoint.tool_name
            if tool_name in seen_tool_names:
                errors.append(f"Duplicate MCP tool name '{tool_name}' detected.")
            else:
                seen_tool_names.add(tool_name)

            auth_profile = endpoint.auth_profile
            if auth_profile not in (None, "none") and auth_profile not in known_auth_profiles:
                errors.append(
                    f"Endpoint '{integration_name}.{endpoint_name}' references unknown auth "
                    f"profile '{auth_profile}'."
                )

            validate_endpoint_path_parameters(
                integration_name=integration_name,
                endpoint_name=endpoint_name,
                path=endpoint.path,
                declared_path_params=endpoint.request.path_params,
                errors=errors,
            )

    if errors:
        raise ConfigurationError("\n".join(errors))


def validate_endpoint_path_parameters(
    *,
    integration_name: str,
    endpoint_name: str,
    path: str,
    declared_path_params: list[str],
    errors: list[str],
) -> None:
    referenced_params = set(PATH_PARAMETER_PATTERN.findall(path))
    declared_params = set(declared_path_params)

    missing_params = sorted(referenced_params - declared_params)
    extra_params = sorted(declared_params - referenced_params)

    if missing_params:
        errors.append(
            f"Endpoint '{integration_name}.{endpoint_name}' path placeholders {missing_params} "
            "must also be listed in request.path_params."
        )

    if extra_params:
        errors.append(
            f"Endpoint '{integration_name}.{endpoint_name}' request.path_params {extra_params} "
            "do not exist in the endpoint path template."
        )