"""Uniform error envelope: {"error": {"code", "message", "details"}} (IMPLEMENTATION_PLAN §6.2).

Messages are Vietnamese because they are shown to users; codes are English.
"""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


def _envelope(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=_envelope(exc.code, exc.message, exc.details))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = jsonable_encoder(exc.errors(), custom_encoder={Exception: str})
        # Our own validators write Vietnamese messages for the user ("Value error, ..."): show the first one.
        own = [e["msg"].split(", ", 1)[1] for e in errors if e.get("type") == "value_error" and ", " in e.get("msg", "")]
        return JSONResponse(
            status_code=422,
            content=_envelope("validation_error", own[0] if own else "Dữ liệu đầu vào không hợp lệ.", {"errors": errors}),
        )
