"""AI model access. Use ``get_router()``; never call a provider directly."""

from __future__ import annotations

from functools import lru_cache

from app.core.config import get_settings
from app.llm.registry import load_registry
from app.llm.router import LLMResult, LLMRouter, LLMUnavailableError

__all__ = ["LLMResult", "LLMRouter", "LLMUnavailableError", "get_router"]


@lru_cache
def get_router() -> LLMRouter:
    return LLMRouter(load_registry(get_settings().models_config_path))
