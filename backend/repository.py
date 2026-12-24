"""All SQL lives here. Every value is bound as a parameter; only table names are interpolated
(from constants) and the IN-list placeholder count (generated, never user text)."""
from __future__ import annotations

from typing import Any, Sequence

from backend.db import DuckDBPool

SILVER = "silver.stg_world_bank_indicators"
GOLD_CAGR = "gold.fct_gdp_cagr_volatility"
GOLD_ANOMALIES = "gold.fct_gdp_anomalies"
REQUIRED_TABLES = (SILVER, GOLD_CAGR, GOLD_ANOMALIES)


def _placeholders(n: int) -> str:
    return ", ".join("?" for _ in range(n))


# -------------------------------------------------------------------- health
def missing_tables(pool: DuckDBPool) -> list[str]:
    rows = pool.query(
        "SELECT table_schema || '.' || table_name AS fq FROM information_schema.tables"
    )
    present = {r["fq"] for r in rows}
    return [t for t in REQUIRED_TABLES if t not in present]


def data_extent(pool: DuckDBPool) -> dict[str, Any]:
    rows = pool.query(
        f"SELECT count(DISTINCT country_iso3) AS countries, min(obs_year) AS first_year, "
        f"max(obs_year) AS last_year, count(*) AS rows FROM {SILVER}"
    )
    return rows[0] if rows else {}


# ----------------------------------------------------------------- countries
def list_countries(pool: DuckDBPool, region: str | None = None) -> list[dict[str, Any]]:
    sql = (
        f"SELECT country_iso3 AS country_code, any_value(country_name) AS country_name, "
        f"any_value(region_name) AS region, any_value(income_level_name) AS income_level, "
        f"min(obs_year) AS first_year, max(obs_year) AS last_year FROM {SILVER}"
    )
    params: list[Any] = []
    if region:
        sql += " WHERE lower(region_name) = lower(?)"
        params.append(region)
    sql += " GROUP BY country_iso3 ORDER BY country_name"
    return pool.query(sql, params)


def get_countries_by_codes(pool: DuckDBPool, codes: Sequence[str]) -> dict[str, dict[str, Any]]:
    if not codes:
        return {}
    rows = pool.query(
        f"SELECT country_iso3 AS country_code, any_value(country_name) AS country_name, "
        f"any_value(region_name) AS region FROM {SILVER} "
        f"WHERE country_iso3 IN ({_placeholders(len(codes))}) GROUP BY country_iso3",
        list(codes),
    )
    return {r["country_code"]: r for r in rows}


# ---------------------------------------------------------------- comparison
def fetch_comparison_rows(
    pool: DuckDBPool, codes: Sequence[str], start_year: int | None, end_year: int | None
) -> list[dict[str, Any]]:
    sql = (
        "SELECT s.country_iso3 AS country_code, s.obs_year AS year, s.gdp_current_usd, "
        "s.gdp_growth_pct, s.inflation_cpi_pct, s.trade_pct_gdp, "
        "g.gdp_cagr_5y_pct, g.gdp_cagr_10y_pct, g.growth_volatility_5y_pct "
        f"FROM {SILVER} s LEFT JOIN {GOLD_CAGR} g "
        "ON g.country_iso3 = s.country_iso3 AND g.obs_year = s.obs_year "
        f"WHERE s.country_iso3 IN ({_placeholders(len(codes))})"
    )
    params: list[Any] = list(codes)
    if start_year is not None:
        sql += " AND s.obs_year >= ?"
        params.append(start_year)
    if end_year is not None:
        sql += " AND s.obs_year <= ?"
        params.append(end_year)
    sql += " ORDER BY s.country_iso3, s.obs_year"
    return pool.query(sql, params)


# ----------------------------------------------------------------- anomalies
def fetch_anomalies(
    pool: DuckDBPool,
    threshold: float,
    country_code: str | None,
    start_year: int | None,
    end_year: int | None,
    direction: str | None,
) -> list[dict[str, Any]]:
    sql = (
        "SELECT country_iso3 AS country_code, country_name, region_name AS region, obs_year AS year, "
        "gdp_growth_pct, rolling_mean_growth_10y, rolling_std_growth_10y, z_score, abs_z_score, "
        f"shock_direction FROM {GOLD_ANOMALIES} WHERE z_score IS NOT NULL AND abs_z_score > ?"
    )
    params: list[Any] = [threshold]
    if country_code:
        sql += " AND country_iso3 = ?"
        params.append(country_code)
    if start_year is not None:
        sql += " AND obs_year >= ?"
        params.append(start_year)
    if end_year is not None:
        sql += " AND obs_year <= ?"
        params.append(end_year)
    if direction == "positive":
        sql += " AND z_score > 0"
    elif direction == "negative":
        sql += " AND z_score < 0"
    sql += " ORDER BY abs_z_score DESC, country_iso3, obs_year"
    return pool.query(sql, params)


# ---------------------------------------------------------------- clustering
def fetch_clustering_features(
    pool: DuckDBPool,
    window_years: int,
    as_of_year: int | None,
    min_growth_obs: int,
    min_inflation_obs: int,
) -> tuple[int | None, list[dict[str, Any]]]:
    """
    Per-country features over the window (as_of - window + 1 .. as_of):
      avg growth, sample sigma of growth, avg inflation, plus latest nominal GDP in window.
    """
    if as_of_year is None:
        as_of_year = pool.scalar(
            f"WITH c AS (SELECT obs_year, count(DISTINCT country_iso3) AS n FROM {SILVER} "
            f"WHERE gdp_growth_pct IS NOT NULL GROUP BY obs_year) "
            f"SELECT max(obs_year) FROM c WHERE n >= 0.6 * (SELECT max(n) FROM c)"
        )
    if as_of_year is None:
        return None, []
    rows = pool.query(
        "SELECT country_iso3 AS country_code, any_value(country_name) AS country_name, "
        "any_value(region_name) AS region, "
        "avg(gdp_growth_pct) AS avg_growth_10y_pct, stddev_samp(gdp_growth_pct) AS growth_volatility_pct, "
        "avg(inflation_cpi_pct) AS avg_inflation_pct, "
        "arg_max(gdp_current_usd, obs_year) FILTER (WHERE gdp_current_usd IS NOT NULL) AS latest_gdp_usd "
        f"FROM {SILVER} WHERE obs_year BETWEEN ? AND ? GROUP BY country_iso3 "
        "HAVING count(gdp_growth_pct) >= ? AND count(inflation_cpi_pct) >= ? "
        "AND stddev_samp(gdp_growth_pct) IS NOT NULL "
        "ORDER BY country_iso3",
        [as_of_year - window_years + 1, as_of_year, min_growth_obs, min_inflation_obs],
    )
    return int(as_of_year), rows

# --------------------------------------------------------------- simulation
def fetch_growth_history(pool: DuckDBPool, code: str, lookback: int) -> list[dict[str, Any]]:
    rows = pool.query(
        f"SELECT obs_year AS year, gdp_growth_pct FROM {SILVER} "
        "WHERE country_iso3 = ? AND gdp_growth_pct IS NOT NULL ORDER BY obs_year DESC LIMIT ?",
        [code, lookback],
    )
    return list(reversed(rows))


def fetch_latest_gdp(pool: DuckDBPool, code: str) -> dict[str, Any] | None:
    rows = pool.query(
        f"SELECT obs_year AS year, gdp_current_usd FROM {SILVER} "
        "WHERE country_iso3 = ? AND gdp_current_usd IS NOT NULL ORDER BY obs_year DESC LIMIT 1",
        [code],
    )
    return rows[0] if rows else None


def fetch_latest_volatility(pool: DuckDBPool, code: str) -> float | None:
    rows = pool.query(
        f"SELECT growth_volatility_5y_pct FROM {GOLD_CAGR} "
        "WHERE country_iso3 = ? AND growth_volatility_5y_pct IS NOT NULL ORDER BY obs_year DESC LIMIT 1",
        [code],
    )
    return rows[0]["growth_volatility_5y_pct"] if rows else None


def fetch_gdp_history(pool: DuckDBPool, code: str, years: int) -> list[dict[str, Any]]:
    rows = pool.query(
        f"SELECT obs_year AS year, gdp_current_usd, gdp_growth_pct FROM {SILVER} "
        "WHERE country_iso3 = ? AND (gdp_current_usd IS NOT NULL OR gdp_growth_pct IS NOT NULL) "
        "ORDER BY obs_year DESC LIMIT ?",
        [code, years],
    )
    return list(reversed(rows))
