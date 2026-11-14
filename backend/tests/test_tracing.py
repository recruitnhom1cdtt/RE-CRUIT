"""F31: Langfuse tracing is optional and sends whitelisted metadata only (no text, no PII)."""

import json

import pytest

from app.core import tracing
from app.services.llm import GeminiLLM, LLMCallMeta, LLMError


class FakeObs:
    def __init__(self, sink, kind, kwargs):
        self.sink, self.kind, self.kwargs = sink, kind, kwargs

    def end(self):
        self.sink.append((self.kind, self.kwargs))


class FakeLangfuse:
    def __init__(self):
        self.events: list = []

    @staticmethod
    def create_trace_id(seed=None):
        return "a" * 32

    def start_span(self, **kw):
        return FakeObs(self.events, "span", kw)

    def start_generation(self, **kw):
        return FakeObs(self.events, "generation", kw)

    def flush(self):
        pass


@pytest.fixture
def fake_lf():
    client = FakeLangfuse()
    tracing.configure(client)
    yield client
    tracing.configure(None)


def _fake_gemini(behaviour):
    llm = GeminiLLM.__new__(GeminiLLM)  # skip the real client / API key

    class S:
        gemini_model = "gemini-test"

    llm._settings = S()
    llm._generate = behaviour
    return llm


SECRET = "Nguyễn Văn A, 0912345678, a@example.com – CV text"


def test_noop_without_keys():
    tracing.configure(None)
    # .env may contain keys on a dev machine; force the unconfigured path
    tracing._client_ready, tracing._client = True, None
    assert not tracing.enabled()
    with tracing.trace("run-1", run_id=1) as tid:
        assert tid is None
    tracing.record_generation(prompt_name="x", prompt_version="v1", model="m", attempts=1, latency_ms=1)
    tracing.configure(None)


def test_generation_metadata_only(fake_lf):
    meta = LLMCallMeta(model="gemini-x-001", prompt_name="screen_cv", prompt_version="v1", attempts=2,
                       latency_ms=1234, input_tokens=900, output_tokens=120, schema_errors=["schema:1"])
    llm = _fake_gemini(lambda *a: ({"answer": SECRET}, meta))
    with tracing.trace("run-7", run_id=7, cv_count=3, candidate_name=SECRET) as tid:
        llm.generate(dict, SECRET, SECRET, [], "screen_cv", "v1")
    assert tid == "a" * 32
    kinds = [k for k, _ in fake_lf.events]
    assert kinds == ["generation", "span"]
    gen = fake_lf.events[0][1]
    assert gen["trace_context"] == {"trace_id": tid}
    assert gen["model"] == "gemini-x-001" and gen["usage_details"] == {"input": 900, "output": 120}
    assert gen["metadata"]["attempts"] == 2 and gen["metadata"]["schema_errors"] == 1
    assert "input" not in gen and "output" not in gen
    span = fake_lf.events[1][1]
    assert "candidate_name" not in span["metadata"]  # non-whitelisted key dropped
    dumped = json.dumps([e[1] for e in fake_lf.events], ensure_ascii=False, default=str)
    for leak in ("Nguyễn", "0912345678", "a@example.com", "CV text"):
        assert leak not in dumped


def test_failed_call_is_traced_as_error(fake_lf):
    def boom(*a):
        raise LLMError("llm_quota_exceeded", "quota")

    with pytest.raises(LLMError):
        _fake_gemini(boom).generate(dict, "s", "t", [], "job_analysis", "v1")
    gen = fake_lf.events[0][1]
    assert gen["level"] == "ERROR" and gen["metadata"]["error_code"] == "llm_quota_exceeded"


def test_tracing_errors_never_break_calls():
    class Broken(FakeLangfuse):
        def start_generation(self, **kw):
            raise RuntimeError("langfuse down")

        def start_span(self, **kw):
            raise RuntimeError("langfuse down")

    tracing.configure(Broken())
    try:
        meta = LLMCallMeta(model="m", prompt_name="p", prompt_version="v1", attempts=1, latency_ms=1)
        with tracing.trace("run-2"):
            out, _ = _fake_gemini(lambda *a: ("ok", meta)).generate(dict, "s", "t", [], "p", "v1")
        assert out == "ok"
    finally:
        tracing.configure(None)
