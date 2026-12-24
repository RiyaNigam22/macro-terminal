"""Domain errors mapped to HTTP responses by the handlers registered in app.py."""
from __future__ import annotations


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class UnprocessableError(AppError):
    status_code = 422
    code = "unprocessable"


class DatabaseUnavailableError(AppError):
    status_code = 503
    code = "database_unavailable"


class PoolExhaustedError(AppError):
    status_code = 503
    code = "pool_exhausted"
