from __future__ import annotations

from dataclasses import dataclass
import os

from agent_framework.openai import OpenAIChatCompletionClient
from openai import AsyncOpenAI

from backend.configuration import LlmConfig

SUPPORTED_LLM_PROVIDERS = frozenset({"openai", "openai_chat_completion"})


class UnsupportedLlmProviderError(ValueError):
    pass


@dataclass(slots=True, frozen=True)
class LlmClientResources:
    client: OpenAIChatCompletionClient
    async_client: AsyncOpenAI


def _resolve_api_key(config: LlmConfig) -> str:
    if config.api_key_env:
        api_key = os.getenv(config.api_key_env)
        if api_key:
            return api_key

    if config.api_key_fallback:
        return config.api_key_fallback

    raise ValueError(
        f"No API key is available for provider '{config.provider}'. "
        f"Set '{config.api_key_env}' or provide api_key_fallback in config.yaml."
    )


def build_llm_client(config: LlmConfig) -> LlmClientResources:
    provider = config.provider.strip().lower()
    if provider not in SUPPORTED_LLM_PROVIDERS:
        supported = ", ".join(sorted(SUPPORTED_LLM_PROVIDERS))
        raise UnsupportedLlmProviderError(
            f"Unsupported llm.provider '{config.provider}'. Expected one of: {supported}."
        )

    async_client = AsyncOpenAI(
        api_key=_resolve_api_key(config),
        base_url=config.base_url,
        timeout=config.request_timeout_seconds,
    )
    client = OpenAIChatCompletionClient(
        model=config.model,
        async_client=async_client,
        instruction_role=config.instruction_role,
    )
    return LlmClientResources(client=client, async_client=async_client)