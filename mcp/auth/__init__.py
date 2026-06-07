from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import os
import re
from typing import Any

import httpx

from ..models import (
	AppConfig,
	EndpointConfig,
	HttpConfig,
	IntegrationConfig,
	JwtAuthProfile,
	OAuth2AuthProfile,
	OAuthProfile,
)

REDACTED_VALUE = "<redacted>"
SENSITIVE_HEADER_NAMES = frozenset(
	{
		"authorization",
		"proxy_authorization",
		"cookie",
		"set_cookie",
		"x_api_key",
	}
)
SENSITIVE_KEY_FRAGMENTS = (
	"authorization",
	"secret",
	"token",
	"cookie",
	"jwt",
	"assertion",
	"password",
)
JWT_PATTERN = re.compile(r"\b[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")


class AuthError(RuntimeError):
	def __init__(
		self,
		message: str,
		*,
		error_type: str = "auth_error",
		details: Mapping[str, Any] | None = None,
	) -> None:
		super().__init__(message)
		self.error_type = error_type
		self.details = dict(details or {})


class BaseAuthAdapter:
	auth_mode = "none"

	async def get_headers(self) -> dict[str, str]:
		return {}

	async def get_httpx_auth(self) -> httpx.Auth | None:
		return None


@dataclass(frozen=True, slots=True)
class ResolvedAuth:
	profile_name: str | None
	auth_mode: str
	adapter: BaseAuthAdapter | None = None

	async def get_headers(self) -> dict[str, str]:
		if self.adapter is None:
			return {}
		return await self.adapter.get_headers()

	async def get_httpx_auth(self) -> httpx.Auth | None:
		if self.adapter is None:
			return None
		return await self.adapter.get_httpx_auth()


def is_sensitive_name(name: str | None) -> bool:
	if not name:
		return False
	normalized = name.lower().replace("-", "_")
	if normalized in SENSITIVE_HEADER_NAMES:
		return True
	return any(fragment in normalized for fragment in SENSITIVE_KEY_FRAGMENTS)


def redact_text(value: str) -> str:
	return JWT_PATTERN.sub(REDACTED_VALUE, value)


def redact_data(value: Any, *, key: str | None = None) -> Any:
	if isinstance(value, Mapping):
		return {str(child_key): redact_data(child_value, key=str(child_key)) for child_key, child_value in value.items()}

	if isinstance(value, list):
		return [redact_data(item, key=key) for item in value]

	if isinstance(value, tuple):
		return [redact_data(item, key=key) for item in value]

	if key and is_sensitive_name(key):
		return REDACTED_VALUE

	if isinstance(value, str):
		return redact_text(value)

	return value


def redact_mapping(mapping: Mapping[str, Any]) -> dict[str, Any]:
	return {str(key): redact_data(value, key=str(key)) for key, value in mapping.items()}


class AuthRegistry:
	def __init__(
		self,
		config: AppConfig,
		*,
		environment: Mapping[str, str] | None = None,
	) -> None:
		self._environment = dict(os.environ if environment is None else environment)
		self._http_config = config.http
		self._profiles = {
			profile_name: self._build_adapter(profile_config)
			for profile_name, profile_config in config.auth_profiles.items()
		}

	def get(self, profile_name: str) -> BaseAuthAdapter:
		try:
			return self._profiles[profile_name]
		except KeyError as exc:
			raise AuthError(
				f"Unknown auth profile '{profile_name}'.",
				error_type="auth_configuration_error",
				details={"profile_name": profile_name},
			) from exc

	def resolve(
		self,
		*,
		integration_name: str,
		endpoint_name: str,
		integration: IntegrationConfig,
		endpoint: EndpointConfig,
	) -> ResolvedAuth:
		profile_name = self.resolve_profile_name(integration=integration, endpoint=endpoint)
		if profile_name is None:
			return ResolvedAuth(profile_name=None, auth_mode="none")

		adapter = self.get(profile_name)
		return ResolvedAuth(profile_name=profile_name, auth_mode=adapter.auth_mode, adapter=adapter)

	@staticmethod
	def resolve_profile_name(
		*,
		integration: IntegrationConfig,
		endpoint: EndpointConfig,
	) -> str | None:
		if endpoint.auth_profile == "none":
			return None
		if endpoint.auth_profile is not None:
			return endpoint.auth_profile
		return integration.default_auth_profile

	def _build_adapter(
		self,
		profile: JwtAuthProfile | OAuthProfile | OAuth2AuthProfile,
	) -> BaseAuthAdapter:
		if isinstance(profile, JwtAuthProfile):
			from .jwt import JwtAuthAdapter

			return JwtAuthAdapter(profile, environment=self._environment)

		if isinstance(profile, OAuthProfile):
			from .oauth import OAuth1AuthAdapter

			return OAuth1AuthAdapter(profile, environment=self._environment)

		if isinstance(profile, OAuth2AuthProfile):
			from .oauth2 import OAuth2AuthAdapter

			return OAuth2AuthAdapter(
				profile,
				environment=self._environment,
				http_config=self._http_config,
			)

		raise TypeError(f"Unsupported auth profile: {type(profile)!r}")


from .jwt import JwtAuthAdapter
from .oauth import OAuth1AuthAdapter
from .oauth2 import OAuth2AuthAdapter

__all__ = [
	"AuthError",
	"AuthRegistry",
	"BaseAuthAdapter",
	"JwtAuthAdapter",
	"OAuth1AuthAdapter",
	"OAuth2AuthAdapter",
	"REDACTED_VALUE",
	"ResolvedAuth",
	"redact_data",
	"redact_mapping",
]