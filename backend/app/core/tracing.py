"""Langfuse tracing (Tracker F31) — optional and privacy-first.

- No LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY → every function is a no-op; the app is unaffected.
- WHITELIST ONLY: we send operational metadata (prompt name/version, model, attempts, latency,
  token counts, error codes, run/job ids). We never send prompts, CV/JD text, quotes, model
  output or any PII. `input`/`output` are never set (PROJECT_CONTEXT §7.6).
- Tracing failures are swallowed: observability must never break screening.
"""

from __future__ import annotations

import contextvars
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from app.core.config import get_settings

# Metadata keys allowed to leave the process. Anything else is dropped.
ALLOWED_METADATA = frozenset({
    "prompt_name", "prompt_version", "attempts", "latency_ms", "schema_errors", "status",
    "error_code", "run_id", "job_id", "rubric_id", "workflow", "candidates", "cv_count",
})

_trace_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("langfuse_trace_id", default=None)
_client: Any = None
_client_ready = False


def configure(client: Any = None) -> None:
    """Test hook: inject a fake client (None → re-read settings lazily)."""
    global _client, _client_ready
    _client, _client_ready = client, client is not None


def _get_client() -> Any:
    global _client, _client_ready
    if _client_ready:
        return _client
    _client_ready = True
    s = get_settings()
    if not s.langfuse_configured:
        _client = None
        return None
    try:
        from langfuse import Langfuse

        _client = Langfuse(public_key=s.langfuse_public_key, secret_key=s.langfuse_secret_key,
                           host=s.langfuse_host, environment=s.app_env)
    except Exception:
        _client = None
    return _client


def enabled() -> bool:
    return _get_client() is not None


_auth_status: str | None = None


def auth_status() -> str | None:
    """Checks the keys against Langfuse once per process (cached): "ok", "unauthorized" or "error".
    None when Langfuse is not configured. Exporting is silent on auth failure, so /api/health uses
    this to make a wrong key visible."""
    global _auth_status
    client = _get_client()
    if client is None:
        return None
    if _auth_status in ("ok", "unauthorized"):
        return _auth_status
    try:
        _auth_status = "ok" if client.auth_check() else "unauthorized"
    except Exception as exc:  # network error vs. rejected key
        msg = str(exc).lower()
        _auth_status = "unauthorized" if ("401" in msg or "unauthor" in msg or "invalid" in msg) else "error"
    return _auth_status


def _clean(meta: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in meta.items() if k in ALLOWED_METADATA and v is not None}


@contextmanager
def trace(seed: str, **metadata: Any) -> Iterator[str | None]:
    """Groups the LLM calls of one workflow (e.g. seed="run-12") under a deterministic trace id."""
    client = _get_client()
    if client is None:
        yield None
        return
    try:
        trace_id = client.create_trace_id(seed=seed)
    except Exception:
        yield None
        return
    token = _trace_id.set(trace_id)
    span = None
    try:
        span = client.start_span(trace_context={"trace_id": trace_id}, name=seed.split("-")[0],
                                 metadata=_clean(metadata))
    except Exception:
        span = None
    try:
        yield trace_id
    finally:
        _trace_id.reset(token)
        try:
            if span is not None:
                span.end()
            client.flush()
        except Exception:
            pass


def record_generation(*, prompt_name: str, prompt_version: str, model: str | None,
                      attempts: int, latency_ms: int, input_tokens: int | None = None,
                      output_tokens: int | None = None, schema_errors: int = 0,
                      error_code: str | None = None) -> None:
    client = _get_client()
    if client is None:
        return
    try:
        kwargs: dict[str, Any] = {}
        tid = _trace_id.get()
        if tid:
            kwargs["trace_context"] = {"trace_id": tid}
        usage = {k: v for k, v in (("input", input_tokens), ("output", output_tokens)) if v is not None}
        gen = client.start_generation(
            name=prompt_name, model=model, version=prompt_version,
            usage_details=usage or None,
            level="ERROR" if error_code else "DEFAULT",
            status_message=error_code,
            metadata=_clean({"prompt_name": prompt_name, "prompt_version": prompt_version,
                             "attempts": attempts, "latency_ms": latency_ms,
                             "schema_errors": schema_errors, "error_code": error_code,
                             "status": "error" if error_code else "ok"}),
            **kwargs,
        )
        gen.end()
    except Exception:
        pass
