#!/usr/bin/env python3
"""
World Bank -> DuckDB Bronze ingestion engine.

Pulls GDP (current US$), real GDP growth (%), CPI inflation (%) and Trade (% of GDP)
from the World Bank V2 REST API plus the country reference list (used downstream to
exclude regional aggregates), and lands them in the `bronze_raw` schema of a local
DuckDB database.

Design guarantees
-----------------
* Idempotent: every record carries a SHA-256 payload hash. Re-running the script
  inserts only new keys, updates only keys whose hash changed, and leaves all other
  rows untouched. Running it N times on unchanged upstream data == running it once.
* Atomic per entity: each indicator is upserted in a single transaction.
* Auditable: every run writes one row per entity to `bronze_raw.ingestion_log`.
* Resilient: HTTP retries with exponential backoff; one failing indicator does not
  abort the rest, but the process exits non-zero so orchestrators can alert.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

import duckdb
import polars as pl
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

LOGGER = logging.getLogger("etl.world_bank")

BASE_URL = "https://api.worldbank.org/v2"
BRONZE_SCHEMA = "bronze_raw"
INDICATORS_TABLE = f"{BRONZE_SCHEMA}.world_bank_indicators"
COUNTRIES_TABLE = f"{BRONZE_SCHEMA}.world_bank_countries"
LOG_TABLE = f"{BRONZE_SCHEMA}.ingestion_log"
STAGING_VIEW = "_stg_batch"

INDICATORS: dict[str, str] = {
    "NY.GDP.MKTP.CD": "GDP (current US$)",
    "NY.GDP.MKTP.KD.ZG": "GDP growth (annual %)",
    "FP.CPI.TOTL.ZG": "Inflation, consumer prices (annual %)",
    "NE.TRD.GNFS.ZS": "Trade (% of GDP)",
}

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "macroeconomic_data.duckdb"

INDICATOR_SCHEMA: dict[str, Any] = {
    "indicator_id": pl.Utf8,
    "indicator_name": pl.Utf8,
    "country_id": pl.Utf8,
    "country_name": pl.Utf8,
    "country_iso3_code": pl.Utf8,
    "obs_year": pl.Utf8,
    "value": pl.Float64,
    "unit": pl.Utf8,
    "obs_status": pl.Utf8,
    "decimals": pl.Int64,
    "payload_hash": pl.Utf8,
    "batch_id": pl.Utf8,
    "ingested_at": pl.Datetime("us"),
}
INDICATOR_KEYS = ["indicator_id", "country_id", "obs_year"]

COUNTRY_SCHEMA: dict[str, Any] = {
    "country_iso3_code": pl.Utf8,
    "iso2_code": pl.Utf8,
    "country_name": pl.Utf8,
    "region_id": pl.Utf8,
    "region_name": pl.Utf8,
    "admin_region_name": pl.Utf8,
    "income_level_id": pl.Utf8,
    "income_level_name": pl.Utf8,
    "lending_type_name": pl.Utf8,
    "capital_city": pl.Utf8,
    "longitude": pl.Float64,
    "latitude": pl.Float64,
    "payload_hash": pl.Utf8,
    "batch_id": pl.Utf8,
    "ingested_at": pl.Datetime("us"),
}
COUNTRY_KEYS = ["country_iso3_code"]

DDL_STATEMENTS = [
    f"CREATE SCHEMA IF NOT EXISTS {BRONZE_SCHEMA}",
    f"""
    CREATE TABLE IF NOT EXISTS {INDICATORS_TABLE} (
        indicator_id        VARCHAR   NOT NULL,
        indicator_name      VARCHAR,
        country_id          VARCHAR   NOT NULL,
        country_name        VARCHAR,
        country_iso3_code   VARCHAR,
        obs_year            VARCHAR   NOT NULL,
        value               DOUBLE,
        unit                VARCHAR,
        obs_status          VARCHAR,
        decimals            BIGINT,
        payload_hash        VARCHAR   NOT NULL,
        batch_id            VARCHAR   NOT NULL,
        ingested_at         TIMESTAMP NOT NULL,
        PRIMARY KEY (indicator_id, country_id, obs_year)
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS {COUNTRIES_TABLE} (
        country_iso3_code   VARCHAR   NOT NULL PRIMARY KEY,
        iso2_code           VARCHAR,
        country_name        VARCHAR,
        region_id           VARCHAR,
        region_name         VARCHAR,
        admin_region_name   VARCHAR,
        income_level_id     VARCHAR,
        income_level_name   VARCHAR,
        lending_type_name   VARCHAR,
        capital_city        VARCHAR,
        longitude           DOUBLE,
        latitude            DOUBLE,
        payload_hash        VARCHAR   NOT NULL,
        batch_id            VARCHAR   NOT NULL,
        ingested_at         TIMESTAMP NOT NULL
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS {LOG_TABLE} (
        batch_id        VARCHAR   NOT NULL,
        entity          VARCHAR   NOT NULL,
        started_at      TIMESTAMP NOT NULL,
        finished_at     TIMESTAMP NOT NULL,
        status          VARCHAR   NOT NULL,
        rows_fetched    BIGINT,
        rows_inserted   BIGINT,
        rows_updated    BIGINT,
        rows_unchanged  BIGINT,
        error_message   VARCHAR
    )
    """,
]


class WorldBankAPIError(RuntimeError):
    """Raised when the World Bank API returns an error payload or malformed response."""


@dataclass(frozen=True)
class UpsertStats:
    fetched: int
    inserted: int
    updated: int
    unchanged: int


def utc_now() -> datetime:
    """Naive UTC timestamp (DuckDB TIMESTAMP is timezone-naive)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# --------------------------------------------------------------------------- HTTP
def build_session() -> requests.Session:
    retry = Retry(
        total=6,
        backoff_factor=1.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
    )
    session = requests.Session()
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": "macro-terminal-etl/1.0 (+analytics-engineering)"})
    return session


def fetch_all_pages(
    session: requests.Session, url: str, params: dict[str, Any], timeout: int = 60
) -> list[dict[str, Any]]:
    """Walk every page of a World Bank V2 endpoint and return the concatenated records."""
    records: list[dict[str, Any]] = []
    page = 1
    while True:
        response = session.get(url, params={**params, "page": page}, timeout=timeout)
        response.raise_for_status()
        try:
            payload = response.json()
        except ValueError as exc:
            raise WorldBankAPIError(f"Non-JSON response from {url}") from exc

        if (
            isinstance(payload, list)
            and payload
            and isinstance(payload[0], dict)
            and "message" in payload[0]
        ):
            raise WorldBankAPIError(f"API error from {url}: {payload[0]['message']}")
        if not isinstance(payload, list) or len(payload) < 2:
            raise WorldBankAPIError(f"Unexpected payload shape from {url}: {str(payload)[:200]}")

        meta, data = payload[0], payload[1]
        records.extend(data or [])
        total_pages = int(meta.get("pages", 1))
        LOGGER.debug("Fetched page %s/%s from %s (%s records)", page, total_pages, url, len(data or []))
        if page >= total_pages:
            break
        page += 1
    return records


# ----------------------------------------------------------------- Normalisation
def payload_hash(record: dict[str, Any]) -> str:
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _nested(record: dict[str, Any], key: str, field: str) -> str | None:
    node = record.get(key)
    if isinstance(node, dict):
        val = node.get(field)
        return val if val not in ("", None) else None
    return None


def normalize_indicator_records(
    records: Iterable[dict[str, Any]], batch_id: str, ingested_at: datetime
) -> pl.DataFrame:
    rows: list[dict[str, Any]] = []
    for rec in records:
        country_id = _nested(rec, "country", "id")
        indicator_id = _nested(rec, "indicator", "id")
        obs_year = rec.get("date")
        if not (country_id and indicator_id and obs_year):
            continue
        rows.append(
            {
                "indicator_id": indicator_id,
                "indicator_name": _nested(rec, "indicator", "value"),
                "country_id": country_id,
                "country_name": _nested(rec, "country", "value"),
                "country_iso3_code": rec.get("countryiso3code") or None,
                "obs_year": str(obs_year),
                "value": _to_float(rec.get("value")),
                "unit": rec.get("unit") or None,
                "obs_status": rec.get("obs_status") or None,
                "decimals": _to_int(rec.get("decimal")),
                "payload_hash": payload_hash(rec),
                "batch_id": batch_id,
                "ingested_at": ingested_at,
            }
        )
    df = pl.DataFrame(rows, schema=INDICATOR_SCHEMA)
    return df.unique(subset=INDICATOR_KEYS, keep="last", maintain_order=True)


def normalize_country_records(
    records: Iterable[dict[str, Any]], batch_id: str, ingested_at: datetime
) -> pl.DataFrame:
    rows: list[dict[str, Any]] = []
    for rec in records:
        iso3 = rec.get("id")
        if not iso3:
            continue
        rows.append(
            {
                "country_iso3_code": iso3,
                "iso2_code": rec.get("iso2Code") or None,
                "country_name": rec.get("name") or None,
                "region_id": _nested(rec, "region", "id"),
                "region_name": _nested(rec, "region", "value"),
                "admin_region_name": _nested(rec, "adminregion", "value"),
                "income_level_id": _nested(rec, "incomeLevel", "id"),
                "income_level_name": _nested(rec, "incomeLevel", "value"),
                "lending_type_name": _nested(rec, "lendingType", "value"),
                "capital_city": rec.get("capitalCity") or None,
                "longitude": _to_float(rec.get("longitude")),
                "latitude": _to_float(rec.get("latitude")),
                "payload_hash": payload_hash(rec),
                "batch_id": batch_id,
                "ingested_at": ingested_at,
            }
        )
    df = pl.DataFrame(rows, schema=COUNTRY_SCHEMA)
    return df.unique(subset=COUNTRY_KEYS, keep="last", maintain_order=True)


# ------------------------------------------------------------------------ Loading
def init_database(con: duckdb.DuckDBPyConnection) -> None:
    for statement in DDL_STATEMENTS:
        con.execute(statement)


def _scalar(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    row = con.execute(sql).fetchone()
    return int(row[0]) if row else 0


def upsert_dataframe(
    con: duckdb.DuckDBPyConnection, table: str, df: pl.DataFrame, key_cols: list[str]
) -> UpsertStats:
    """
    Hash-aware upsert. New keys are inserted, keys with a changed payload_hash are
    updated, identical rows are left untouched. Executed inside a single transaction.
    """
    if df.is_empty():
        return UpsertStats(0, 0, 0, 0)

    join_cond = " AND ".join(f"t.{c} = s.{c}" for c in key_cols)
    all_cols = df.columns
    non_key_cols = [c for c in all_cols if c not in key_cols]
    set_clause = ", ".join(f"{c} = s.{c}" for c in non_key_cols)
    insert_cols = ", ".join(all_cols)
    select_cols = ", ".join(f"s.{c}" for c in all_cols)

    con.register(STAGING_VIEW, df.to_arrow())
    try:
        n_new = _scalar(
            con,
            f"SELECT count(*) FROM {STAGING_VIEW} s "
            f"WHERE NOT EXISTS (SELECT 1 FROM {table} t WHERE {join_cond})",
        )
        n_changed = _scalar(
            con,
            f"SELECT count(*) FROM {STAGING_VIEW} s JOIN {table} t ON {join_cond} "
            f"WHERE t.payload_hash <> s.payload_hash",
        )

        con.execute("BEGIN TRANSACTION")
        try:
            if n_changed:
                con.execute(
                    f"UPDATE {table} AS t SET {set_clause} FROM {STAGING_VIEW} AS s "
                    f"WHERE {join_cond} AND t.payload_hash <> s.payload_hash"
                )
            if n_new:
                con.execute(
                    f"INSERT INTO {table} ({insert_cols}) SELECT {select_cols} FROM {STAGING_VIEW} s "
                    f"WHERE NOT EXISTS (SELECT 1 FROM {table} t WHERE {join_cond})"
                )
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    finally:
        con.unregister(STAGING_VIEW)

    return UpsertStats(
        fetched=df.height,
        inserted=n_new,
        updated=n_changed,
        unchanged=df.height - n_new - n_changed,
    )


def write_log(
    con: duckdb.DuckDBPyConnection,
    batch_id: str,
    entity: str,
    started_at: datetime,
    status: str,
    stats: UpsertStats | None = None,
    error: str | None = None,
) -> None:
    stats = stats or UpsertStats(0, 0, 0, 0)
    con.execute(
        f"INSERT INTO {LOG_TABLE} VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            batch_id,
            entity,
            started_at,
            utc_now(),
            status,
            stats.fetched,
            stats.inserted,
            stats.updated,
            stats.unchanged,
            error,
        ],
    )


# ----------------------------------------------------------------- Orchestration
def ingest_countries(
    con: duckdb.DuckDBPyConnection, session: requests.Session, batch_id: str, timeout: int
) -> UpsertStats:
    records = fetch_all_pages(
        session, f"{BASE_URL}/country", {"format": "json", "per_page": 500}, timeout
    )
    df = normalize_country_records(records, batch_id, utc_now())
    return upsert_dataframe(con, COUNTRIES_TABLE, df, COUNTRY_KEYS)


def ingest_indicator(
    con: duckdb.DuckDBPyConnection,
    session: requests.Session,
    indicator_id: str,
    start_year: int,
    end_year: int,
    per_page: int,
    batch_id: str,
    timeout: int,
) -> UpsertStats:
    records = fetch_all_pages(
        session,
        f"{BASE_URL}/country/all/indicator/{indicator_id}",
        {"format": "json", "per_page": per_page, "date": f"{start_year}:{end_year}"},
        timeout,
    )
    df = normalize_indicator_records(records, batch_id, utc_now())
    return upsert_dataframe(con, INDICATORS_TABLE, df, INDICATOR_KEYS)


def run(
    db_path: Path,
    indicators: list[str],
    start_year: int,
    end_year: int,
    per_page: int = 10_000,
    timeout: int = 60,
    session: requests.Session | None = None,
) -> int:
    """Run a full ingestion batch. Returns the number of failed entities."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    session = session or build_session()
    batch_id = uuid.uuid4().hex
    failures = 0

    LOGGER.info("Batch %s -> %s", batch_id, db_path)
    con = duckdb.connect(str(db_path))
    try:
        init_database(con)

        entities: list[tuple[str, Callable[[], UpsertStats]]] = [
            ("countries", lambda: ingest_countries(con, session, batch_id, timeout))
        ]
        for ind in indicators:
            entities.append(
                (
                    ind,
                    lambda ind=ind: ingest_indicator(
                        con, session, ind, start_year, end_year, per_page, batch_id, timeout
                    ),
                )
            )

        for entity, task in entities:
            started = utc_now()
            try:
                stats = task()
                write_log(con, batch_id, entity, started, "SUCCESS", stats)
                LOGGER.info(
                    "%-20s fetched=%-6s inserted=%-6s updated=%-6s unchanged=%-6s",
                    entity, stats.fetched, stats.inserted, stats.updated, stats.unchanged,
                )
            except Exception as exc:  # noqa: BLE001 - isolate per-entity failures
                failures += 1
                LOGGER.exception("Entity %s failed", entity)
                write_log(con, batch_id, entity, started, "FAILED", error=str(exc)[:2000])
    finally:
        con.close()
    return failures


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest World Bank indicators into DuckDB (bronze_raw).")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--start-year", type=int, default=1960)
    parser.add_argument("--end-year", type=int, default=datetime.now().year)
    parser.add_argument(
        "--indicators", nargs="+", default=list(INDICATORS),
        help="World Bank indicator codes (default: all four project indicators).",
    )
    parser.add_argument("--per-page", type=int, default=10_000)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)-8s %(name)s | %(message)s",
    )
    if args.start_year > args.end_year:
        LOGGER.error("--start-year must be <= --end-year")
        return 2
    failures = run(
        db_path=args.db_path,
        indicators=args.indicators,
        start_year=args.start_year,
        end_year=args.end_year,
        per_page=args.per_page,
        timeout=args.timeout,
    )
    if failures:
        LOGGER.error("%s entit(y/ies) failed", failures)
        return 1
    LOGGER.info("Ingestion complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
