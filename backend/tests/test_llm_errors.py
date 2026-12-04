"""Gemini 4xx errors tell HR what to fix (bad key, region, model) and never leak the API key."""

from app.services.llm import client_error_message


class FakeAPIError(Exception):
    def __init__(self, code, message, reason=None):
        super().__init__(message)
        self.code, self.message = code, message
        self.details = {"error": {"details": [{"reason": reason}] if reason else []}}


def test_invalid_key_is_named_and_masked():
    msg = client_error_message(FakeAPIError(400, "API key not valid. Key AIzaSyA1234567890abcdefghijklmnop", "API_KEY_INVALID"))
    assert "HTTP 400" in msg and "không hợp lệ" in msg and "API_KEY_INVALID" in msg
    assert "AIzaSy" not in msg


def test_region_and_model_hints():
    assert "khu vực" in client_error_message(FakeAPIError(400, "User location is not supported for the API use."))
    assert "GEMINI_MODEL" in client_error_message(FakeAPIError(404, "models/gemini-x is not found"))
