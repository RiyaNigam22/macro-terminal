"""FastAPI application factory."""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator

import duckdb
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from backend import __version__
from backend.config import Settings
from backend.db import PoolProvider
from backend.errors import AppError
from backend.routers import analytics, countries, health, simulation
from backend.routers.pipeline import router as pipeline_router
from monitoring.api.router import create_router

LOGGER = logging.getLogger("backend.app")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)-8s %(name)s | %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        provider = PoolProvider(settings)
        provider.start()  # never raises: a missing DB means degraded mode, not a crash
        app.state.pool_provider = provider
        try:
            yield
        finally:
            provider.close()

    app = FastAPI(
        title="Macroeconomic Terminal API",
        version=__version__,
        description="Analytics API over World Bank macro data (DuckDB gold marts).",
        lifespan=lifespan,
    )
    app.state.settings = settings

    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Process-Time-Ms"],
    )
    

    @app.middleware("http")
    async def timing_middleware(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - start) * 1000:.1f}"
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, "code": exc.code})

    @app.exception_handler(duckdb.Error)
    async def duckdb_error_handler(request: Request, exc: duckdb.Error) -> JSONResponse:
        LOGGER.exception("DuckDB error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "A database error occurred while processing the request.", "code": "database_error"},
        )

    prefix = settings.api_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(countries.router, prefix=prefix)
    app.include_router(analytics.router, prefix=prefix)
    app.include_router(simulation.router, prefix=prefix)
    app.include_router(pipeline_router)


    app.include_router(create_router())

    return app

