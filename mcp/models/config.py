from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ServerConfig(StrictModel):
    name: str = "BB1 MCP"
    host: str = "127.0.0.1"
    port: int = 9000
    path: str = "/mcp"
    log_level: Literal["debug", "info", "warning", "error", "critical"] = "info"
    strict_startup: bool = True

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("server.path must start with '/'.")
        return value


class HttpConfig(StrictModel):
    default_timeout_seconds: int = 20
    verify_tls: bool = True
    max_retries: int = 2


class WebSearchToolConfig(StrictModel):
    enabled: bool = True
    tool_name: str = "web_search"
    provider: Literal["duckduckgo"] = "duckduckgo"
    region: str = "wt-wt"
    safe_search: Literal["off", "moderate", "strict"] = "moderate"
    max_results: int = 5
    timeout_seconds: int = 10


class ToolsConfig(StrictModel):
    web_search: WebSearchToolConfig = Field(default_factory=WebSearchToolConfig)


class JwtAuthProfile(StrictModel):
    type: Literal["jwt"]
    mode: Literal["bearer", "assertion"] = "bearer"
    token_env: str | None = None
    issuer: str | None = None
    subject: str | None = None
    audience: str | None = None
    algorithm: str | None = None
    key_env: str | None = None
    header_name: str = "Authorization"
    scheme: str = "Bearer"

    @model_validator(mode="after")
    def validate_mode_requirements(self) -> "JwtAuthProfile":
        if self.mode == "bearer" and not self.token_env:
            raise ValueError("jwt bearer profiles require token_env.")
        if self.mode == "assertion":
            required_fields = {
                "issuer": self.issuer,
                "audience": self.audience,
                "algorithm": self.algorithm,
                "key_env": self.key_env,
            }
            missing_fields = [name for name, value in required_fields.items() if not value]
            if missing_fields:
                raise ValueError(
                    "jwt assertion profiles require values for: " + ", ".join(missing_fields)
                )
        return self


class OAuthProfile(StrictModel):
    type: Literal["oauth"]
    consumer_key_env: str
    consumer_secret_env: str
    access_token_env: str
    token_secret_env: str
    signature_method: Literal["HMAC-SHA1", "RSA-SHA1", "PLAINTEXT"] = "HMAC-SHA1"


class OAuth2AuthProfile(StrictModel):
    type: Literal["oauth2"]
    grant_type: Literal["client_credentials", "refresh_token"] = "client_credentials"
    token_url: str
    client_id_env: str
    client_secret_env: str
    scopes: list[str] = Field(default_factory=list)
    refresh_token_env: str | None = None

    @field_validator("token_url")
    @classmethod
    def validate_token_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("oauth2 token_url must start with http:// or https://.")
        return value

    @model_validator(mode="after")
    def validate_grant_type_requirements(self) -> "OAuth2AuthProfile":
        if self.grant_type == "refresh_token" and not self.refresh_token_env:
            raise ValueError("oauth2 refresh_token grant requires refresh_token_env.")
        return self


AuthProfileConfig = Annotated[
    JwtAuthProfile | OAuthProfile | OAuth2AuthProfile,
    Field(discriminator="type"),
]


class EndpointRequestConfig(StrictModel):
    path_params: list[str] = Field(default_factory=list)
    query_params: list[str] = Field(default_factory=list)
    headers: list[str] = Field(default_factory=list)
    json_body: bool = False


class EndpointConfig(StrictModel):
    enabled: bool = True
    tool_name: str
    description: str
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    path: str
    auth_profile: str | None = None
    request: EndpointRequestConfig = Field(default_factory=EndpointRequestConfig)

    @field_validator("method", mode="before")
    @classmethod
    def normalize_method(cls, value: str) -> str:
        return str(value).upper()

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("endpoint paths must start with '/'.")
        return value


class IntegrationConfig(StrictModel):
    enabled: bool = True
    base_url: str
    timeout_seconds: int | None = None
    verify_tls: bool | None = None
    default_auth_profile: str | None = None
    default_headers: dict[str, str] = Field(default_factory=dict)
    endpoints: dict[str, EndpointConfig] = Field(default_factory=dict)

    @field_validator("base_url")
    @classmethod
    def normalize_base_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("integration base_url must start with http:// or https://.")
        return value.rstrip("/")


class AppConfig(StrictModel):
    server: ServerConfig = Field(default_factory=ServerConfig)
    http: HttpConfig = Field(default_factory=HttpConfig)
    tools: ToolsConfig = Field(default_factory=ToolsConfig)
    auth_profiles: dict[str, AuthProfileConfig] = Field(default_factory=dict)
    integrations: dict[str, IntegrationConfig] = Field(default_factory=dict)