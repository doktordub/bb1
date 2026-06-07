from __future__ import annotations

from collections.abc import Mapping

import httpx
from authlib.integrations.httpx_client import (
    OAuth1Auth,
    SIGNATURE_HMAC_SHA1,
    SIGNATURE_PLAINTEXT,
    SIGNATURE_RSA_SHA1,
)

from ..models import OAuthProfile
from . import AuthError, BaseAuthAdapter

SIGNATURE_METHODS = {
    "HMAC-SHA1": SIGNATURE_HMAC_SHA1,
    "RSA-SHA1": SIGNATURE_RSA_SHA1,
    "PLAINTEXT": SIGNATURE_PLAINTEXT,
}


class OAuth1AuthAdapter(BaseAuthAdapter):
    auth_mode = "oauth"

    def __init__(self, profile: OAuthProfile, *, environment: Mapping[str, str]) -> None:
        self._profile = profile
        self._environment = environment
        self._auth: httpx.Auth | None = None

    async def get_httpx_auth(self) -> httpx.Auth:
        if self._auth is None:
            signature_method = SIGNATURE_METHODS[self._profile.signature_method]
            consumer_secret = self._require_env(
                self._profile.consumer_secret_env,
                "OAuth consumer secret",
            )
            auth_kwargs = {
                "client_id": self._require_env(
                    self._profile.consumer_key_env,
                    "OAuth consumer key",
                ),
                "token": self._require_env(
                    self._profile.access_token_env,
                    "OAuth access token",
                ),
                "token_secret": self._require_env(
                    self._profile.token_secret_env,
                    "OAuth token secret",
                ),
                "signature_method": signature_method,
            }

            if self._profile.signature_method == "RSA-SHA1":
                auth_kwargs["rsa_key"] = consumer_secret
            else:
                auth_kwargs["client_secret"] = consumer_secret

            self._auth = OAuth1Auth(**auth_kwargs)

        return self._auth

    def _require_env(self, variable_name: str, label: str) -> str:
        value = self._environment.get(variable_name)
        if value:
            return value

        raise AuthError(
            f"{label} environment variable '{variable_name}' is not set.",
            details={"env_var": variable_name},
        )


__all__ = ["OAuth1AuthAdapter"]