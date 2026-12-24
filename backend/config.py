"""Runtime configuration, resolved from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "macroeconomic_data.duckdb"
DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ValueError(f"Environment variable {name} must be >= {minimum}, got {value}")
    return value


def _float_env(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be a number, got {raw!r}") from exc


@dataclass(frozen=True)
class Settings:
    """
    MACRO_DB_PATH            DuckDB file (default: <repo>/data/macroeconomic_data.duckdb)
    MACRO_CORS_ORIGINS       comma-separated origins, or "*" (default: local dev servers)
    MACRO_POOL_SIZE          cursors in the connection pool (default 8)
    MACRO_POOL_TIMEOUT       seconds to wait for a free cursor (default 10)
    MACRO_POOL_RETRY_SECONDS minimum seconds between reconnect attempts (default 5)
    MACRO_LOG_LEVEL          DEBUG | INFO | WARNING | ERROR (default INFO)
    MACRO_HOST / MACRO_PORT  bind address used by `python -m backend.main`
    """

    db_path: Path = DEFAULT_DB_PATH
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    pool_size: int = 8
    pool_acquire_timeout: float = 10.0
    pool_retry_seconds: float = 5.0
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000

    @classmethod
    def from_env(cls) -> "Settings":
        origins_raw = os.environ.get("MACRO_CORS_ORIGINS", "")
        origins = tuple(o.strip() for o in origins_raw.split(",") if o.strip()) or DEFAULT_CORS_ORIGINS
        return cls(
            db_path=Path(os.environ.get("MACRO_DB_PATH", str(DEFAULT_DB_PATH))),
            cors_origins=origins,
            pool_size=_int_env("MACRO_POOL_SIZE", 8),
            pool_acquire_timeout=_float_env("MACRO_POOL_TIMEOUT", 10.0),
            pool_retry_seconds=_float_env("MACRO_POOL_RETRY_SECONDS", 5.0),
            log_level=os.environ.get("MACRO_LOG_LEVEL", "INFO").upper(),
            host=os.environ.get("MACRO_HOST", "0.0.0.0"),
            port=_int_env("MACRO_PORT", 8000),
        )
