"""Several Gemini keys: when one key's DAILY quota is used up, the next key is used; per-minute limits
are waited out instead, and when every key is exhausted the usual quota error is raised."""

import pytest
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.services.llm import GeminiLLM, KeyRing, LLMError


class Out(BaseModel):
    ok: bool


class QuotaError(Exception):
    code = 429

    def __init__(self, per_day=True):
        super().__init__("Quota exceeded: GenerateRequestsPerDayPerProjectPerModel" if per_day else "PerMinute")


class Resp:
    text = '{"ok": true}'
    usage_metadata = None
    model_version = "fake"


class Client:
    def __init__(self, key, fails):
        self.key, self.fails, self.calls = key, fails, 0
        self.models = self

    def generate_content(self, **_):
        self.calls += 1
        if self.fails:
            raise QuotaError()
        return Resp()


def _llm(fail_keys):
    llm = object.__new__(GeminiLLM)
    llm._settings = get_settings()
    llm._keys = KeyRing(["k1", "k2", "k3"], lambda k: Client(k, k in fail_keys))
    return llm


def test_settings_merge_keys_without_duplicates():
    s = Settings(gemini_api_key="a", gemini_api_keys=" b, a ,,c ", gemini_model="m")
    assert s.gemini_keys == ["a", "b", "c"] and s.gemini_configured


def test_daily_quota_moves_to_the_next_key_and_stays_there():
    llm = _llm({"k1"})
    out, _ = llm._generate(Out, "sys", "task", [], "p", "v1")
    assert out.ok and llm._keys.current()[0] == 1
    llm._generate(Out, "sys", "task", [], "p", "v1")
    assert llm._keys._clients[0].calls == 1  # the exhausted key is not tried again


def test_all_keys_exhausted_raises_quota_error():
    llm = _llm({"k1", "k2", "k3"})
    with pytest.raises(LLMError) as e:
        llm._generate(Out, "sys", "task", [], "p", "v1")
    assert e.value.code == "llm_quota_exceeded"
    assert [c.calls for c in llm._keys._clients] == [1, 1, 1]


class Overloaded(Exception):
    code = 503


def test_overloaded_main_model_falls_back_to_the_lighter_model(monkeypatch):
    from types import SimpleNamespace

    used = []

    def generate_content(model, **_):
        used.append(model)
        if model == "main":
            raise Overloaded("503 UNAVAILABLE high demand")
        return Resp()

    llm = object.__new__(GeminiLLM)
    llm._settings = SimpleNamespace(gemini_model="main", gemini_fallback_model="lite", llm_temperature=0.1,
                                    schema_max_retry=2, rate_limit_max_waits=3)
    llm._keys = KeyRing(["k"], lambda k: SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    out, meta = llm._generate(Out, "sys", "task", [], "p", "v1")
    assert out.ok and used == ["main", "lite"]
