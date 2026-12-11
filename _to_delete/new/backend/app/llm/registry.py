"""Loads ``config/models.yml`` into typed model and role definitions."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_ENV = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")


def _expand(value: Any) -> Any:
    """Replace ${VAR} and ${VAR:-default} with environment values, recursively."""
    if isinstance(value, str):
        return _ENV.sub(lambda m: os.environ.get(m.group(1), m.group(2) or ""), value)
    if isinstance(value, list):
        return [_expand(v) for v in value]
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    return value


@dataclass(frozen=True)
class ModelSpec:
    alias: str
    model: str
    api_key: str | None = None
    api_base: str | None = None
    timeout: float = 30
    retries: int = 1
    temperature: float | None = 0.2  # null in models.yml = don't send it
    max_tokens: int = 700
    dimensions: int | None = None
    requires: tuple[str, ...] = ()
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def provider(self) -> str:
        return self.model.split("/", 1)[0]

    @property
    def is_fake(self) -> bool:
        return self.provider == "fake"

    def unavailable_reason(self) -> str | None:
        """Why this model can't be used right now (missing key etc.), or None if usable."""
        if self.is_fake:
            return None
        for req in self.requires:
            if not getattr(self, req, None):
                return f"{req} not set"
        keyless = {"ollama", "ollama_chat", "vertex_ai", "bedrock", "sagemaker", "hosted_vllm"}
        if self.provider not in keyless and not self.api_key:
            return "API key not set"
        return None


@dataclass
class CircuitBreakerConfig:
    failures: int = 5
    cooldown: float = 60


@dataclass
class ModelRegistry:
    models: dict[str, ModelSpec]
    roles: dict[str, list[str]]
    breaker: CircuitBreakerConfig

    def candidates(self, role: str) -> list[ModelSpec]:
        """Models for a role, in fallback order, with unusable ones removed."""
        override = os.environ.get(f"LLM_ROLE_{role.upper()}")
        aliases = [a.strip() for a in override.split(",")] if override else self.roles.get(role, [])
        out = []
        for alias in aliases:
            spec = self.models.get(alias)
            if spec is None:
                raise KeyError(f"Role '{role}' refers to unknown model '{alias}' in models.yml")
            if spec.unavailable_reason() is None:
                out.append(spec)
        return out

    def describe(self) -> dict[str, list[dict[str, Any]]]:
        """Safe summary (no secrets) of every role and which models are usable."""
        result = {}
        for role in self.roles:
            override = os.environ.get(f"LLM_ROLE_{role.upper()}")
            aliases = [a.strip() for a in override.split(",")] if override else self.roles[role]
            result[role] = [
                {
                    "alias": a,
                    "model": self.models[a].model if a in self.models else None,
                    "available": a in self.models and self.models[a].unavailable_reason() is None,
                    "reason": self.models[a].unavailable_reason() if a in self.models else "unknown alias",
                }
                for a in aliases
            ]
        return result


def load_registry(path: Path) -> ModelRegistry:
    raw = yaml.safe_load(Path(path).read_text()) or {}
    raw = _expand(raw)
    defaults = raw.get("defaults", {}) or {}
    cb = defaults.pop("circuit_breaker", {}) or {}
    known = {"model", "api_key", "api_base", "timeout", "retries", "temperature", "max_tokens", "dimensions",
             "requires"}
    models = {}
    for alias, cfg in (raw.get("models") or {}).items():
        if "model" not in cfg:
            raise ValueError(f"Model '{alias}' in models.yml has no 'model' value")
        merged = {**{k: v for k, v in defaults.items() if k in known}, **cfg}
        req = merged.get("requires") or ()
        models[alias] = ModelSpec(
            alias=alias,
            model=merged["model"],
            api_key=merged.get("api_key") or None,
            api_base=merged.get("api_base") or None,
            timeout=float(merged.get("timeout", 30)),
            retries=int(merged.get("retries", 1)),
            temperature=None if merged.get("temperature", 0.2) is None else float(merged["temperature"]
                                                                                  if "temperature" in merged else 0.2),
            max_tokens=int(merged.get("max_tokens", 700)),
            dimensions=int(merged["dimensions"]) if merged.get("dimensions") else None,
            requires=tuple([req] if isinstance(req, str) else req),
            extra={k: v for k, v in cfg.items() if k not in known},
        )
    roles = {name: list(aliases or []) for name, aliases in (raw.get("roles") or {}).items()}
    for role, aliases in roles.items():
        for a in aliases:
            if a not in models:
                raise ValueError(f"Role '{role}' refers to unknown model '{a}' in models.yml")
    return ModelRegistry(
        models=models,
        roles=roles,
        breaker=CircuitBreakerConfig(failures=int(cb.get("failures", 5)), cooldown=float(cb.get("cooldown", 60))),
    )
