"""
ASGI entrypoint.

    uvicorn backend.main:app --host 0.0.0.0 --port 8000         (from the repo root)
    python -m backend.main
"""
from __future__ import annotations

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app import create_app as _create_app
from backend.config import Settings

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "https://macro-terminal-zeta.vercel.app",
]


def create_app() -> FastAPI:
    application = _create_app()
    application.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return application


app = create_app()


def run() -> None:
    settings = Settings.from_env()
    uvicorn.run(
        "backend.main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    run()