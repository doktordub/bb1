from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from typing import Any

from backend.configuration import AppConfig


def configure_logging(config: AppConfig) -> None:
    level_name = config.observability.log_level.upper()
    log_level = getattr(logging, level_name, logging.INFO)

    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=log_level,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )

    root_logger.setLevel(log_level)


def build_log_context(
    config: AppConfig,
    *,
    session_id: str | None = None,
    route: str | None = None,
    request_id: str | None = None,
    tool_name: str | None = None,
    **fields: Any,
) -> dict[str, Any]:
    context: dict[str, Any] = {
        "session_id": session_id,
        "route": route,
        "request_id": request_id,
        "provider": config.llm.provider,
        "model": config.llm.model,
        "tool_name": tool_name,
    }
    context.update(fields)
    return {
        key: value
        for key, value in context.items()
        if value is not None and value != ""
    }


def format_log_context(context: Mapping[str, Any]) -> str:
    return json.dumps(dict(context), sort_keys=True, default=str)


def emit_log(
    logger: logging.Logger,
    level: int,
    message: str,
    **context: Any,
) -> None:
    if context:
        logger.log(level, "%s | %s", message, format_log_context(context))
        return

    logger.log(level, message)