"""
DuckDB connection pool.

A single read-only DuckDB connection is opened per process; the pool hands out
independent cursors derived from it (DuckDB cursors are safe to use concurrently from
different threads, each with its own transaction state). FastAPI runs sync endpoints in
a thread pool, so each request borrows one cursor via a context manager and returns it.

Operational note: DuckDB takes a file lock. While this API holds the database open, no
other process (ETL, dbt) can write to it. Stop the API (or all workers) before running
`make extract` / `make dbt-build`, then start it again. If the file does not exist yet,
or is locked by a writer, the API starts in degraded mode and retries lazily.
"""
from __future__ import annotations

import logging
import math
import queue
import threading
import time
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator, Sequence

import duckdb

from backend.config import Settings
from backend.errors import DatabaseUnavailableError, PoolExhaustedError

LOGGER = logging.getLogger("backend.db")


def _clean(value: Any) -> Any:
    """Make DuckDB values JSON-safe: Decimal -> float, NaN/inf -> None."""
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


class DuckDBPool:
    def __init__(
        self,
        db_path: Path,
        size: int = 8,
        acquire_timeout: float = 10.0,
        read_only: bool = True,
    ) -> None:
        self._db_path = Path(db_path)
        self._size = size
        self._timeout = acquire_timeout
        self._read_only = read_only
        self._root: duckdb.DuckDBPyConnection | None = None
        self._queue: queue.Queue[duckdb.DuckDBPyConnection] = queue.Queue()
        self._closed = False

    # ---------------------------------------------------------------- lifecycle
    def open(self) -> None:
        if not self._db_path.exists():
            raise DatabaseUnavailableError(
                f"Database file not found at {self._db_path}. Run `make extract` and `make dbt-build` first."
            )
        try:
            self._root = duckdb.connect(str(self._db_path), read_only=self._read_only)
        except duckdb.Error as exc:
            raise DatabaseUnavailableError(f"Cannot open database {self._db_path}: {exc}") from exc
        for _ in range(self._size):
            self._queue.put(self._root.cursor())
        self._closed = False
        LOGGER.info("DuckDB pool open: %s (size=%s, read_only=%s)", self._db_path, self._size, self._read_only)

    def close(self) -> None:
        self._closed = True
        while True:
            try:
                self._queue.get_nowait().close()
            except queue.Empty:
                break
            except duckdb.Error:  # pragma: no cover - best effort
                pass
        if self._root is not None:
            try:
                self._root.close()
            finally:
                self._root = None

    @property
    def is_open(self) -> bool:
        return self._root is not None and not self._closed

    # ---------------------------------------------------------------- borrowing
    @contextmanager
    def connection(self) -> Iterator[duckdb.DuckDBPyConnection]:
        if not self.is_open:
            raise DatabaseUnavailableError("Database pool is not open.")
        try:
            cursor = self._queue.get(timeout=self._timeout)
        except queue.Empty as exc:
            raise PoolExhaustedError(
                f"No database cursor became available within {self._timeout:.0f}s."
            ) from exc

        broken = False
        try:
            yield cursor
        except duckdb.Error:
            broken = True
            raise
        finally:
            if broken and self._root is not None:
                try:
                    cursor.close()
                    cursor = self._root.cursor()
                except duckdb.Error:  # pragma: no cover - pool shrinks rather than crashing
                    LOGGER.exception("Failed to replace broken cursor")
                    return
            if self.is_open:
                self._queue.put(cursor)
            else:
                try:
                    cursor.close()
                except duckdb.Error:  # pragma: no cover
                    pass

    def query(self, sql: str, params: Sequence[Any] | None = None) -> list[dict[str, Any]]:
        """Run a parameterised query and return rows as JSON-safe dicts."""
        with self.connection() as cur:
            result = cur.execute(sql, list(params or []))
            columns = [d[0] for d in result.description]
            return [dict(zip(columns, (_clean(v) for v in row))) for row in result.fetchall()]

    def scalar(self, sql: str, params: Sequence[Any] | None = None) -> Any:
        rows = self.query(sql, params)
        if not rows:
            return None
        return next(iter(rows[0].values()))


class PoolProvider:
    """Hot-swap read-only pools, retaining old pools until request leases finish."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._pool: DuckDBPool | None = None
        self._path: Path | None = None
        self._lock = threading.RLock()
        self._last_attempt = 0.0
        self._last_error: str | None = None
        self._leases: dict[DuckDBPool, int] = {}
        self._retired: set[DuckDBPool] = set()
        self._pointer = settings.db_path.parent / "active_database.txt"

    def _selected_path(self) -> Path:
        if not self._pointer.exists():
            return self._settings.db_path.resolve()
        name = self._pointer.read_text(encoding="utf-8").strip()
        if not name or Path(name).name != name or not name.endswith(".duckdb"):
            raise DatabaseUnavailableError("Invalid active database pointer")
        return (self._pointer.parent / name).resolve()

    def _refresh_locked(self) -> None:
        try:
            desired = self._selected_path()
        except (OSError, DatabaseUnavailableError) as exc:
            self._last_error = str(exc)
            LOGGER.warning("Invalid database pointer: %s", exc)
            return
        if self._pool is not None and self._pool.is_open and desired == self._path:
            return
        now = time.monotonic()
        if now - self._last_attempt < self._settings.pool_retry_seconds:
            return
        self._last_attempt = now
        replacement = DuckDBPool(
            desired, size=self._settings.pool_size,
            acquire_timeout=self._settings.pool_acquire_timeout, read_only=True,
        )
        try:
            replacement.open()
        except DatabaseUnavailableError as exc:
            self._last_error = exc.detail
            LOGGER.warning("Cannot switch to %s: %s", desired, exc.detail)
            return
        previous = self._pool
        self._pool, self._path = replacement, desired
        self._last_error = None
        LOGGER.info("Active database switched to %s", desired)
        if previous is not None:
            if self._leases.get(previous, 0):
                self._retired.add(previous)
            else:
                previous.close()

    def start(self) -> None:
        with self._lock:
            self._last_attempt = -float("inf")
            self._refresh_locked()

    def get(self) -> DuckDBPool:
        """Compatibility method. Prefer lease() for request-scoped usage."""
        with self._lock:
            self._refresh_locked()
            if self._pool is not None and self._pool.is_open:
                return self._pool
            raise DatabaseUnavailableError(self._last_error or "Database is not available.")

    @contextmanager
    def lease(self) -> Iterator[DuckDBPool]:
        with self._lock:
            self._refresh_locked()
            pool = self._pool
            if pool is None or not pool.is_open:
                raise DatabaseUnavailableError(self._last_error or "Database is not available.")
            self._leases[pool] = self._leases.get(pool, 0) + 1
        try:
            yield pool
        finally:
            with self._lock:
                remaining = self._leases[pool] - 1
                if remaining:
                    self._leases[pool] = remaining
                else:
                    del self._leases[pool]
                    if pool in self._retired:
                        self._retired.remove(pool)
                        pool.close()

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def close(self) -> None:
        with self._lock:
            if self._pool is not None:
                self._pool.close()
                self._pool = None
            for pool in list(self._retired):
                pool.close()
            self._retired.clear()
            self._leases.clear()
