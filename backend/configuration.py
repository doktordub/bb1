from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ServerConfig(StrictModel):
    host: str
    port: int


class LlmConfig(StrictModel):
    provider: str
    base_url: str
    model: str
    api_key_env: str
    api_key_fallback: str
    temperature: float
    request_timeout_seconds: int
    max_context_window_tokens: int
    max_output_tokens: int
    tool_eviction_threshold: float = 0.5
    truncation_threshold: float = 0.8
    keep_last_tool_call_groups: int = 4
    instruction_role: str
    streaming: bool = True


class AgentConfig(StrictModel):
    name: str
    instruction_file: str


class ContextConfig(StrictModel):
    max_visible_messages: int
    reject_overlapping_requests: bool


class StreamConfig(StrictModel):
    heartbeat_seconds: int


class McpConfig(StrictModel):
    url: str
    request_timeout_seconds: int
    tool_name_prefix: str
    allowed_tools: list[str] = Field(default_factory=list)
    approval_mode: str


class ObservabilityConfig(StrictModel):
    log_level: str
    enable_otel: bool


class AppConfig(StrictModel):
    server: ServerConfig
    llm: LlmConfig
    agent: AgentConfig
    context: ContextConfig
    stream: StreamConfig
    mcp: McpConfig
    observability: ObservabilityConfig


def default_config_path() -> Path:
    return Path(__file__).resolve().with_name("config.yaml")


def load_config(config_path: Path | None = None) -> AppConfig:
    resolved_path = config_path or default_config_path()

    with resolved_path.open("r", encoding="utf-8") as config_file:
        raw_config = yaml.safe_load(config_file) or {}

    return AppConfig.model_validate(raw_config)
