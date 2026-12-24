"""
ASGI entrypoint.

    uvicorn backend.main:app --host 0.0.0.0 --port 8000         (from the repo root)
    python -m backend.main
"""
from __future__ import annotations

import uvicorn

from backend.app import create_app
from backend.config import Settings

app = create_app()
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows requests from localhost and 172.18.147.106
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def run() -> None:
    settings = Settings.from_env()
    uvicorn.run("backend.main:app", host=settings.host, port=settings.port, log_level=settings.log_level.lower())


if __name__ == "__main__":
    run()
