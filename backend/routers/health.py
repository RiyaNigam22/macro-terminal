from __future__ import annotations

import logging

import duckdb
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from backend import __version__, repository
from backend.errors import AppError

LOGGER = logging.getLogger("backend.health")
router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness + data readiness")
def health(request: Request) -> JSONResponse:
    provider = request.app.state.pool_provider
    try:
        pool = provider.get()
        missing = repository.missing_tables(pool)
        if missing:
            return JSONResponse(
                status_code=503,
                content={"status": "degraded", "version": __version__,
                         "detail": "Required dbt models are missing.", "missing_tables": missing},
            )
        return JSONResponse(
            {"status": "ok", "version": __version__, "data": repository.data_extent(pool)}
        )
    except AppError as exc:
        return JSONResponse(status_code=503, content={"status": "degraded", "version": __version__, "detail": exc.detail})
    except duckdb.Error as exc:
        LOGGER.exception("Health check query failed")
        return JSONResponse(status_code=503, content={"status": "degraded", "version": __version__, "detail": str(exc)})
