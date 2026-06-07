from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class RegisteredTool:
	name: str
	description: str
	handler: Callable[..., Any]


from .rest_endpoints import build_rest_endpoint_tools
from .web_search import build_web_search_tool

__all__ = [
	"RegisteredTool",
	"build_rest_endpoint_tools",
	"build_web_search_tool",
]