from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Mapping
from typing import Annotated, Any

from pydantic import Field

from ..models import HttpConfig, ToolResult, WebSearchToolConfig
from . import RegisteredTool

try:
    from ddgs import DDGS
    from ddgs.exceptions import (
        DDGSException as DuckDuckGoSearchException,
        RatelimitException,
        TimeoutException,
    )
except ImportError:  # pragma: no cover - dependency presence is validated by requirements
    DDGS = None

    class DuckDuckGoSearchException(RuntimeError):
        pass

    class RatelimitException(DuckDuckGoSearchException):
        pass

    class TimeoutException(DuckDuckGoSearchException):
        pass


DDGSFactory = Callable[..., Any]

SAFE_SEARCH_MAP = {
    "off": "off",
    "moderate": "moderate",
    "strict": "on",
}


class DuckDuckGoSearchService:
    def __init__(
        self,
        tool_config: WebSearchToolConfig,
        http_config: HttpConfig,
        *,
        ddgs_factory: DDGSFactory | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        if DDGS is None and ddgs_factory is None:
            raise RuntimeError(
                "ddgs is not installed. Install dependencies from "
                "mcp/requirements.txt into mcp/.venv before enabling web_search."
            )

        self._tool_config = tool_config
        self._http_config = http_config
        self._ddgs_factory = ddgs_factory or DDGS
        self._logger = logger or logging.getLogger(__name__)

    async def search(self, query: str) -> ToolResult:
        normalized_query = query.strip()
        if not normalized_query:
            result = ToolResult.failure(
                tool=self._tool_config.tool_name,
                integration=self._tool_config.provider,
                endpoint="text_search",
                status_code=None,
                error_type="validation_error",
                message="Search query must not be empty.",
                details={},
                meta=self._build_meta(duration_ms=0, result_count=0),
            )
            self._log_result(result, query=normalized_query)
            return result

        started = time.perf_counter()
        try:
            raw_results = await asyncio.to_thread(self._perform_search, normalized_query)
        except TimeoutException as exc:
            result = self._failure_result(
                error_type="timeout_error",
                message="DuckDuckGo search timed out.",
                query=normalized_query,
                started=started,
                reason=str(exc),
            )
            self._log_result(result, query=normalized_query)
            return result
        except RatelimitException as exc:
            result = self._failure_result(
                error_type="rate_limit_error",
                message="DuckDuckGo search rate limit exceeded.",
                query=normalized_query,
                started=started,
                reason=str(exc),
            )
            self._log_result(result, query=normalized_query)
            return result
        except DuckDuckGoSearchException as exc:
            result = self._failure_result(
                error_type="search_error",
                message="DuckDuckGo search failed.",
                query=normalized_query,
                started=started,
                reason=str(exc),
            )
            self._log_result(result, query=normalized_query)
            return result
        except Exception as exc:  # pragma: no cover - defensive fallback
            self._logger.exception("web_search unexpected failure")
            result = self._failure_result(
                error_type="search_error",
                message="DuckDuckGo search failed unexpectedly.",
                query=normalized_query,
                started=started,
                reason=str(exc),
            )
            self._log_result(result, query=normalized_query)
            return result

        normalized_results = [
            self._normalize_result(index=index, result=result)
            for index, result in enumerate(raw_results, start=1)
        ]
        result = ToolResult.success(
            tool=self._tool_config.tool_name,
            integration=self._tool_config.provider,
            endpoint="text_search",
            status_code=200,
            data={
                "query": normalized_query,
                "results": normalized_results,
            },
            meta=self._build_meta(
                duration_ms=self._duration_ms(started),
                result_count=len(normalized_results),
            ),
        )
        self._log_result(result, query=normalized_query)
        return result

    def _perform_search(self, query: str) -> list[Mapping[str, Any]]:
        with self._ddgs_factory(
            timeout=self._tool_config.timeout_seconds,
            verify=self._http_config.verify_tls,
        ) as client:
            return list(
                client.text(
                    query,
                    region=self._tool_config.region,
                    safesearch=SAFE_SEARCH_MAP[self._tool_config.safe_search],
                    max_results=self._tool_config.max_results,
                )
            )

    def _failure_result(
        self,
        *,
        error_type: str,
        message: str,
        query: str,
        started: float,
        reason: str,
    ) -> ToolResult:
        return ToolResult.failure(
            tool=self._tool_config.tool_name,
            integration=self._tool_config.provider,
            endpoint="text_search",
            status_code=None,
            error_type=error_type,
            message=message,
            details={
                "query": query,
                "reason": reason,
            },
            meta=self._build_meta(
                duration_ms=self._duration_ms(started),
                result_count=0,
            ),
        )

    def _build_meta(self, *, duration_ms: int, result_count: int) -> dict[str, Any]:
        return {
            "provider": self._tool_config.provider,
            "region": self._tool_config.region,
            "safe_search": self._tool_config.safe_search,
            "result_count": result_count,
            "duration_ms": duration_ms,
        }

    @staticmethod
    def _duration_ms(started: float) -> int:
        return int((time.perf_counter() - started) * 1000)

    @staticmethod
    def _normalize_result(*, index: int, result: Mapping[str, Any]) -> dict[str, Any]:
        normalized = {
            "rank": index,
            "title": result.get("title"),
            "url": result.get("href") or result.get("url"),
            "snippet": result.get("body") or result.get("snippet"),
        }
        if result.get("source") is not None:
            normalized["source"] = result.get("source")
        return normalized

    def _log_result(self, result: ToolResult, *, query: str) -> None:
        payload = {
            "ok": result.ok,
            "tool": result.tool,
            "integration": result.integration,
            "endpoint": result.endpoint,
            "error_type": None if result.error is None else result.error.type,
            "query_length": len(query),
            "meta": result.meta,
        }
        log_method = self._logger.info if result.ok else self._logger.warning
        log_method("mcp_search_request %s", payload)


def build_web_search_tool(
    tool_config: WebSearchToolConfig,
    http_config: HttpConfig,
    *,
    ddgs_factory: DDGSFactory | None = None,
    logger: logging.Logger | None = None,
) -> RegisteredTool:
    service = DuckDuckGoSearchService(
        tool_config,
        http_config,
        ddgs_factory=ddgs_factory,
        logger=logger,
    )

    async def web_search(
        query: Annotated[str, Field(description="Search query text.")],
    ) -> ToolResult:
        return await service.search(query)

    web_search.__name__ = "web_search_handler"
    web_search.__doc__ = "Search the public web through DuckDuckGo."

    return RegisteredTool(
        name=tool_config.tool_name,
        description="Search the public web through DuckDuckGo.",
        handler=web_search,
    )


__all__ = ["DuckDuckGoSearchService", "build_web_search_tool"]