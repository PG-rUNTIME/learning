import pytest

from app.llm.registry import load_registry
from app.llm.router import LLMRouter, LLMUnavailableError

YAML = """
defaults:
  timeout: 5
  retries: 0
  circuit_breaker: {failures: 2, cooldown: 60}
models:
  a: {model: openai/x, api_key: "${TEST_KEY_A:-}"}
  b: {model: fake/echo}
  c: {model: anthropic/y, api_key: "${TEST_KEY_C:-}"}
  emb: {model: fake/echo, dimensions: 8}
roles:
  chat: [a, b, c]
  embedding: [emb]
"""


@pytest.fixture
def registry(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_ROLE_CHAT", raising=False)
    monkeypatch.delenv("LLM_ROLE_EMBEDDING", raising=False)
    p = tmp_path / "models.yml"
    p.write_text(YAML)
    return p


def test_models_without_keys_are_skipped(registry, monkeypatch):
    monkeypatch.delenv("TEST_KEY_A", raising=False)
    reg = load_registry(registry)
    assert [m.alias for m in reg.candidates("chat")] == ["b"]
    monkeypatch.setenv("TEST_KEY_A", "sk-1")
    reg = load_registry(registry)
    assert [m.alias for m in reg.candidates("chat")] == ["a", "b"]


def test_role_override_from_env(registry, monkeypatch):
    monkeypatch.setenv("TEST_KEY_C", "k")
    monkeypatch.setenv("LLM_ROLE_CHAT", "c,b")
    assert [m.alias for m in load_registry(registry).candidates("chat")] == ["c", "b"]


def test_unknown_alias_in_role_is_an_error(tmp_path):
    p = tmp_path / "m.yml"
    p.write_text("models: {a: {model: fake/x}}\nroles: {chat: [a, missing]}\n")
    with pytest.raises(ValueError, match="missing"):
        load_registry(p)


async def test_fallback_to_next_model_on_error(registry, monkeypatch):
    monkeypatch.setenv("TEST_KEY_A", "sk-1")
    router = LLMRouter(load_registry(registry))
    real = router._complete_one

    async def flaky(spec, *a, **kw):
        if spec.alias == "a":
            raise TimeoutError("provider down")
        return await real(spec, *a, **kw)

    monkeypatch.setattr(router, "_complete_one", flaky)
    res = await router.complete("chat", [{"role": "user", "content": "hello"}])
    assert res.model_alias == "b"
    assert res.attempts[0]["model"] == "a" and res.attempts[0]["error"] == "TimeoutError"


async def test_circuit_breaker_skips_failing_model(registry, monkeypatch):
    monkeypatch.setenv("TEST_KEY_A", "sk-1")
    router = LLMRouter(load_registry(registry))
    calls = []
    real = router._complete_one

    async def flaky(spec, *a, **kw):
        calls.append(spec.alias)
        if spec.alias == "a":
            raise RuntimeError("down")
        return await real(spec, *a, **kw)

    monkeypatch.setattr(router, "_complete_one", flaky)
    for _ in range(3):
        await router.complete("chat", [{"role": "user", "content": "hi"}])
    assert calls == ["a", "b", "a", "b", "b"]  # after 2 failures "a" is skipped


async def test_no_usable_model_raises(registry, monkeypatch):
    monkeypatch.setenv("LLM_ROLE_CHAT", "a")
    monkeypatch.delenv("TEST_KEY_A", raising=False)
    with pytest.raises(LLMUnavailableError):
        await LLMRouter(load_registry(registry)).complete("chat", [{"role": "user", "content": "x"}])


async def test_embeddings_have_configured_size(registry):
    vecs, alias = await LLMRouter(load_registry(registry)).embed(["give way at the circle", "speed"])
    assert alias == "emb" and len(vecs) == 2 and len(vecs[0]) == 8


def test_shipped_models_yml_is_valid():
    from app.core.config import get_settings

    reg = load_registry(get_settings().models_config_path)
    for role in ("tutor", "explain", "query_rewrite", "guard", "embedding", "ocr"):
        assert role in reg.roles
    dims = {reg.models[a].dimensions for a in reg.roles["embedding"]}
    assert len(dims) == 1, "all embedding models in one role must share a vector size"


async def test_real_litellm_path_with_mock_response(tmp_path):
    """Exercises the real LiteLLM call (no network) using its built-in mock_response."""
    p = tmp_path / "m.yml"
    p.write_text("models:\n  m: {model: anthropic/claude-haiku-5-5, api_key: sk-test, mock_response: 'Give way.'}\n"
                 "roles: {mockrole: [m]}\n")
    res = await LLMRouter(load_registry(p)).complete("mockrole", [{"role": "user", "content": "circle?"}])
    assert res.text == "Give way." and res.model_alias == "m"
