"""Calls AI models by *role*, with fallback, retries and a circuit breaker.

Application code never names a model. It asks for a role ("tutor", "embedding"),
and the router tries the models configured for that role in order.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import time
from dataclasses import dataclass, field
from typing import Any

import structlog

from app.core import metrics
from app.llm.registry import ModelRegistry, ModelSpec

log = structlog.get_logger(__name__)


class LLMUnavailableError(RuntimeError):
    """No model for the role could produce a result."""


@dataclass
class LLMResult:
    text: str
    model_alias: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    attempts: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class _BreakerState:
    failures: int = 0
    open_until: float = 0.0


class LLMRouter:
    def __init__(self, registry: ModelRegistry):
        self.registry = registry
        self._breakers: dict[str, _BreakerState] = {}

    # ------------------------------------------------------------------ helpers
    def _is_open(self, alias: str) -> bool:
        st = self._breakers.get(alias)
        return bool(st and st.open_until > time.monotonic())

    def _record(self, alias: str, ok: bool) -> None:
        st = self._breakers.setdefault(alias, _BreakerState())
        if ok:
            st.failures, st.open_until = 0, 0.0
            return
        st.failures += 1
        if st.failures >= self.registry.breaker.failures:
            st.open_until = time.monotonic() + self.registry.breaker.cooldown
            log.warning("llm.circuit_open", model=alias, cooldown=self.registry.breaker.cooldown)

    def _candidates(self, role: str) -> list[ModelSpec]:
        specs = self.registry.candidates(role)
        if not specs:
            raise LLMUnavailableError(
                f"No usable model for role '{role}'. Set an API key for one of its models in models.yml."
            )
        healthy = [s for s in specs if not self._is_open(s.alias)]
        return healthy or specs  # if every breaker is open, try anyway rather than fail instantly

    @staticmethod
    def _kwargs(spec: ModelSpec) -> dict[str, Any]:
        kw: dict[str, Any] = {"timeout": spec.timeout}
        if spec.api_key:
            kw["api_key"] = spec.api_key
        if spec.api_base:
            kw["api_base"] = spec.api_base
        kw.update(spec.extra)
        return kw

    # ------------------------------------------------------------------ chat
    async def complete(
        self,
        role: str,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
        json_mode: bool = False,
    ) -> LLMResult:
        attempts: list[dict[str, Any]] = []
        for spec in self._candidates(role):
            for attempt in range(spec.retries + 1):
                started = time.perf_counter()
                try:
                    result = await self._complete_one(spec, messages, max_tokens, temperature, json_mode)
                except Exception as exc:  # noqa: BLE001 - any provider error triggers fallback
                    ms = int((time.perf_counter() - started) * 1000)
                    attempts.append({"model": spec.alias, "error": type(exc).__name__, "ms": ms})
                    metrics.LLM_CALLS.labels(role=role, model=spec.alias, outcome="error").inc()
                    log.warning("llm.call_failed", role=role, model=spec.alias, attempt=attempt + 1,
                                error=str(exc)[:300])
                    self._record(spec.alias, ok=False)
                    if attempt < spec.retries:
                        await asyncio.sleep(min(2 ** attempt * 0.5, 4))
                    continue
                result.latency_ms = int((time.perf_counter() - started) * 1000)
                result.attempts = attempts + [{"model": spec.alias, "ok": True, "ms": result.latency_ms}]
                self._record(spec.alias, ok=True)
                metrics.LLM_CALLS.labels(role=role, model=spec.alias, outcome="ok").inc()
                metrics.LLM_LATENCY.labels(role=role, model=spec.alias).observe(result.latency_ms / 1000)
                metrics.LLM_TOKENS.labels(model=spec.alias, kind="prompt").inc(result.prompt_tokens)
                metrics.LLM_TOKENS.labels(model=spec.alias, kind="completion").inc(result.completion_tokens)
                log.info("llm.call_ok", role=role, model=spec.alias, ms=result.latency_ms,
                         tokens_in=result.prompt_tokens, tokens_out=result.completion_tokens,
                         cost_usd=round(result.cost_usd, 6))
                return result
        raise LLMUnavailableError(f"All models failed for role '{role}': {attempts}")

    async def _complete_one(self, spec, messages, max_tokens, temperature, json_mode) -> LLMResult:
        if spec.is_fake:
            return _fake_complete(spec, messages)
        import litellm  # imported lazily: it is slow to import

        # Newer models reject some sampling params (e.g. temperature); drop them instead of failing.
        litellm.drop_params = True
        kw = self._kwargs(spec)
        if json_mode:
            kw["response_format"] = {"type": "json_object"}
        temp = spec.temperature if temperature is None else temperature
        if temp is not None:
            kw["temperature"] = temp
        resp = await litellm.acompletion(
            model=spec.model,
            messages=messages,
            max_tokens=max_tokens or spec.max_tokens,
            **kw,
        )
        text = (resp.choices[0].message.content or "").strip()
        if not text:
            raise ValueError(f"empty response (finish_reason={resp.choices[0].finish_reason})")
        usage = getattr(resp, "usage", None)
        try:
            cost = float(litellm.completion_cost(completion_response=resp) or 0.0)
        except Exception:  # noqa: BLE001 - unknown prices are fine
            cost = 0.0
        return LLMResult(
            text=text,
            model_alias=spec.alias,
            model=spec.model,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            cost_usd=cost,
        )

    # ------------------------------------------------------------------ embeddings
    async def embed(self, texts: list[str], *, batch_size: int = 64) -> tuple[list[list[float]], str]:
        """Embed texts with the first working embedding model. Returns (vectors, model_alias)."""
        errors = []
        for spec in self._candidates("embedding"):
            try:
                vectors: list[list[float]] = []
                for i in range(0, len(texts), batch_size):
                    vectors.extend(await self._embed_one(spec, texts[i : i + batch_size]))
                self._record(spec.alias, ok=True)
                metrics.LLM_CALLS.labels(role="embedding", model=spec.alias, outcome="ok").inc()
                return vectors, spec.alias
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{spec.alias}: {exc}")
                self._record(spec.alias, ok=False)
                metrics.LLM_CALLS.labels(role="embedding", model=spec.alias, outcome="error").inc()
                log.warning("llm.embed_failed", model=spec.alias, error=str(exc)[:300])
        raise LLMUnavailableError(f"All embedding models failed: {errors}")

    async def _embed_one(self, spec: ModelSpec, texts: list[str]) -> list[list[float]]:
        if spec.is_fake:
            return [_fake_embedding(t, spec.dimensions or 1536) for t in texts]
        import litellm

        kw = self._kwargs(spec)
        if spec.dimensions and spec.provider in {"openai", "azure", "gemini", "vertex_ai"}:
            kw["dimensions"] = spec.dimensions
        resp = await litellm.aembedding(model=spec.model, input=texts, **kw)
        vectors = [d["embedding"] if isinstance(d, dict) else d.embedding for d in resp.data]
        if spec.dimensions and any(len(v) != spec.dimensions for v in vectors):
            raise ValueError(f"expected {spec.dimensions}-dim vectors, got {len(vectors[0])}")
        return vectors


# ---------------------------------------------------------------------- fake model
def _fake_complete(spec: ModelSpec, messages: list[dict[str, str]]) -> LLMResult:
    """Deterministic stand-in used in tests and keyless local development."""
    system = next((m["content"] for m in messages if m["role"] == "system"), "")
    user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    if "Reply with JSON" in system:
        on_topic = any(w in user.lower() for w in ("road", "car", "drive", "driving", "sign", "speed", "lane",
                                                   "overtake", "licence", "license", "robot", "pedestrian",
                                                   "park", "junction", "roundabout", "vehicle"))
        text = '{"on_topic": %s}' % ("true" if on_topic else "false")
    elif "Rewrite" in system:
        text = user.splitlines()[-1].replace("Follow-up:", "").strip()
    else:
        text = f"[fake answer] {user[-200:]}"
    return LLMResult(text=text, model_alias=spec.alias, model=spec.model, prompt_tokens=len(user) // 4,
                     completion_tokens=len(text) // 4)


def _fake_embedding(text: str, dim: int) -> list[float]:
    """Bag-of-words hashing embedding: similar texts get similar vectors."""
    vec = [0.0] * dim
    for word in text.lower().split():
        word = "".join(ch for ch in word if ch.isalnum())
        if len(word) < 3:
            continue
        h = int(hashlib.md5(word.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]
