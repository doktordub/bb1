from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
import time
from typing import Any

import httpx

from ..models import HttpConfig, OAuth2AuthProfile
from . import AuthError, BaseAuthAdapter, redact_data


@dataclass(slots=True)
class OAuth2TokenState:
    access_token: str
    token_type: str
    expires_at: float | None = None
    refresh_token: str | None = None

    def is_expired(self, *, skew_seconds: int = 30) -> bool:
        if self.expires_at is None:
            return False
        return time.time() >= self.expires_at - skew_seconds


class OAuth2AuthAdapter(BaseAuthAdapter):
    auth_mode = "oauth2"

    def __init__(
        self,
        profile: OAuth2AuthProfile,
        *,
        environment: Mapping[str, str],
        http_config: HttpConfig,
    ) -> None:
        self._profile = profile
        self._environment = environment
        self._http_config = http_config
        self._token_state: OAuth2TokenState | None = None
        self._lock = asyncio.Lock()

    async def get_headers(self) -> dict[str, str]:
        token_state = await self._get_token_state()
        token_type = token_state.token_type.strip() or "Bearer"
        return {"Authorization": f"{token_type} {token_state.access_token}"}

    async def _get_token_state(self) -> OAuth2TokenState:
        if self._token_state is not None and not self._token_state.is_expired():
            return self._token_state

        async with self._lock:
            if self._token_state is not None and not self._token_state.is_expired():
                return self._token_state

            self._token_state = await self._fetch_token_state()
            return self._token_state

    async def _fetch_token_state(self) -> OAuth2TokenState:
        client_id = self._require_env(self._profile.client_id_env, "OAuth2 client id")
        client_secret = self._require_env(
            self._profile.client_secret_env,
            "OAuth2 client secret",
        )
        requested_refresh_token = self._get_refresh_token()

        form_data = {"grant_type": self._profile.grant_type}
        if self._profile.scopes:
            form_data["scope"] = " ".join(self._profile.scopes)
        if requested_refresh_token is not None:
            form_data["refresh_token"] = requested_refresh_token

        timeout = httpx.Timeout(self._http_config.default_timeout_seconds)
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                verify=self._http_config.verify_tls,
                follow_redirects=True,
            ) as client:
                response = await client.post(
                    self._profile.token_url,
                    data=form_data,
                    auth=(client_id, client_secret),
                    headers={"Accept": "application/json"},
                )
        except httpx.HTTPError as exc:
            raise AuthError("OAuth2 token acquisition failed.") from exc

        payload = self._decode_response_payload(response)
        if response.is_error:
            raise AuthError(
                "OAuth2 token acquisition failed.",
                details={
                    "status_code": response.status_code,
                    "response_body": redact_data(payload),
                },
            )

        access_token = payload.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise AuthError(
                "OAuth2 token response did not include an access_token.",
                details={"response_body": redact_data(payload)},
            )

        expires_in = self._coerce_expires_in(payload.get("expires_in"))
        refresh_token = payload.get("refresh_token") or requested_refresh_token
        expires_at = time.time() + expires_in if expires_in is not None else None

        return OAuth2TokenState(
            access_token=access_token,
            token_type=str(payload.get("token_type") or "Bearer"),
            expires_at=expires_at,
            refresh_token=refresh_token if isinstance(refresh_token, str) else None,
        )

    def _get_refresh_token(self) -> str | None:
        if self._profile.grant_type != "refresh_token":
            return None

        if self._token_state is not None and self._token_state.refresh_token:
            return self._token_state.refresh_token

        return self._require_env(self._profile.refresh_token_env, "OAuth2 refresh token")

    def _decode_response_payload(self, response: httpx.Response) -> dict[str, Any]:
        try:
            payload = response.json()
        except ValueError:
            body_text = response.text.strip()
            if not body_text:
                return {}
            truncated = body_text[:1000]
            return {"raw_body": truncated}

        if isinstance(payload, dict):
            return payload
        return {"raw_body": payload}

    @staticmethod
    def _coerce_expires_in(value: Any) -> int | None:
        if value is None:
            return None
        try:
            return max(int(value), 0)
        except (TypeError, ValueError):
            return None

    def _require_env(self, variable_name: str | None, label: str) -> str:
        if not variable_name:
            raise AuthError(f"{label} is not configured.")

        value = self._environment.get(variable_name)
        if value:
            return value

        raise AuthError(
            f"{label} environment variable '{variable_name}' is not set.",
            details={"env_var": variable_name},
        )


__all__ = ["OAuth2AuthAdapter", "OAuth2TokenState"]