from __future__ import annotations

from typing import Iterator
from fastapi import Request
from backend.db import DuckDBPool, PoolProvider


def get_provider(request: Request) -> PoolProvider:
    return request.app.state.pool_provider


def get_pool(request: Request) -> Iterator[DuckDBPool]:
    """Keep a pool alive until this request finishes."""
    with get_provider(request).lease() as pool:
        yield pool
