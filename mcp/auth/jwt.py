from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone

import jwt

from ..models import JwtAuthProfile
from . import AuthError, BaseAuthAdapter


class JwtAuthAdapter(BaseAuthAdapter):
    auth_mode = "jwt"

    def __init__(self, profile: JwtAuthProfile, *, environment: Mapping[str, str]) -> None:
        self._profile = profile
        self._environment = environment

    async def get_headers(self) -> dict[str, str]:
        token = self._build_token()
        self._ensure_not_expired(token)
        return {self._profile.header_name: self._format_header_value(token)}

    def _build_token(self) -> str:
        if self._profile.mode == "bearer":
            return self._require_env(self._profile.token_env, "JWT bearer token")

        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=5)
        claims = {
            "iss": self._profile.issuer,
            "aud": self._profile.audience,
            "iat": int(now.timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        if self._profile.subject:
            claims["sub"] = self._profile.subject

        signing_key = self._require_env(self._profile.key_env, "JWT signing key")
        encoded = jwt.encode(claims, signing_key, algorithm=self._profile.algorithm)
        if isinstance(encoded, bytes):
            return encoded.decode("utf-8")
        return encoded

    def _ensure_not_expired(self, token: str) -> None:
        try:
            payload = jwt.decode(
                token,
                options={
                    "verify_signature": False,
                    "verify_exp": False,
                    "verify_aud": False,
                },
            )
        except jwt.PyJWTError as exc:
            raise AuthError("JWT token is malformed.") from exc

        expiration = payload.get("exp")
        if expiration is None:
            return

        try:
            expiration_value = float(expiration)
        except (TypeError, ValueError) as exc:
            raise AuthError("JWT token has an invalid exp claim.") from exc

        if datetime.now(timezone.utc).timestamp() >= expiration_value:
            raise AuthError("JWT token is expired.")

    def _format_header_value(self, token: str) -> str:
        scheme = self._profile.scheme.strip()
        if not scheme:
            return token
        return f"{scheme} {token}"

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


__all__ = ["JwtAuthAdapter"]