"""
Test fixtures: a synthetic DuckDB with the same silver/gold schema the dbt project produces.
Gold tables are derived with the same window logic as the dbt models, so API tests exercise
realistic shapes (gaps, nulls, shocks) without needing World Bank access or dbt.
"""
from __future__ import annotations

import duckdb
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings

# code, name, region, income, mean growth, sigma, mean inflation
COUNTRIES = [
    ("USA", "United States", "North America", "High income", 2.5, 1.0, 2.5),
    ("DEU", "Germany", "Europe & Central Asia", "High income", 1.5, 1.2, 1.8),
    ("JPN", "Japan", "East Asia & Pacific", "High income", 0.8, 1.3, 0.5),
    ("FRA", "France", "Europe & Central Asia", "High income", 1.6, 1.1, 1.7),
    ("CHN", "China", "East Asia & Pacific", "Upper middle income", 8.0, 1.8, 2.5),
    ("IND", "India", "South Asia", "Lower middle income", 6.5, 2.0, 6.0),
    ("VNM", "Viet Nam", "East Asia & Pacific", "Lower middle income", 6.5, 1.5, 4.5),
    ("BGD", "Bangladesh", "South Asia", "Lower middle income", 6.0, 1.2, 6.0),
    ("NGA", "Nigeria", "Sub-Saharan Africa", "Lower middle income", 3.5, 3.5, 12.0),
    ("ARG", "Argentina", "Latin America & Caribbean", "Upper middle income", 1.5, 5.0, 35.0),
    ("TUR", "Turkiye", "Europe & Central Asia", "Upper middle income", 5.0, 4.0, 25.0),
    ("BRA", "Brazil", "Latin America & Caribbean", "Upper middle income", 2.0, 3.0, 6.5),
    ("EGY", "Egypt, Arab Rep.", "Middle East & North Africa", "Lower middle income", 4.0, 1.5, 12.0),
    ("ETH", "Ethiopia", "Sub-Saharan Africa", "Low income", 8.0, 2.0, 14.0),
    ("SHT", "Shorthistoria", "North America", "High income", 2.0, 1.0, 2.0),  # only 5 years of data
]
YEARS = range(1990, 2025)


def build_fixture_db(path) -> None:
    rng = np.random.default_rng(7)
    con = duckdb.connect(str(path))
    con.execute("CREATE SCHEMA silver; CREATE SCHEMA gold;")
    con.execute(
        """
        CREATE TABLE silver.stg_world_bank_indicators (
            country_iso3 VARCHAR, country_iso2 VARCHAR, country_name VARCHAR, region_name VARCHAR,
            income_level_name VARCHAR, obs_year INTEGER, gdp_current_usd DECIMAL(24,2),
            gdp_growth_pct DOUBLE, inflation_cpi_pct DOUBLE, trade_pct_gdp DOUBLE,
            latest_ingested_at TIMESTAMP)
        """
    )
    for code, name, region, income, mu, sd, infl in COUNTRIES:
        gdp = 5e11
        years = range(2020, 2025) if code == "SHT" else YEARS
        for y in years:
            g = float(rng.normal(mu, sd))
            if y == 2009:
                g = mu - 7.0
            if y == 2020:
                g = mu - 8.0
            gdp *= 1 + g / 100
            inflation = None if (code == "IND" and y == 1995) else float(abs(rng.normal(infl, max(0.3, infl * 0.2))))
            con.execute(
                "INSERT INTO silver.stg_world_bank_indicators VALUES (?,?,?,?,?,?,?,?,?,?, now())",
                [code, code[:2], name, region, income, y, round(gdp, 2), g, inflation, 40.0 + float(rng.random() * 10)],
            )
    con.execute(
        """
        CREATE TABLE gold.fct_gdp_cagr_volatility AS
        WITH w AS (
          SELECT *,
            first_value(gdp_current_usd) OVER (PARTITION BY country_iso3 ORDER BY obs_year
                RANGE BETWEEN 5 PRECEDING AND 5 PRECEDING) AS gdp_5y_ago,
            first_value(gdp_current_usd) OVER (PARTITION BY country_iso3 ORDER BY obs_year
                RANGE BETWEEN 10 PRECEDING AND 10 PRECEDING) AS gdp_10y_ago,
            stddev_samp(gdp_growth_pct) OVER (PARTITION BY country_iso3 ORDER BY obs_year
                RANGE BETWEEN 4 PRECEDING AND CURRENT ROW) AS sig,
            count(gdp_growth_pct) OVER (PARTITION BY country_iso3 ORDER BY obs_year
                RANGE BETWEEN 4 PRECEDING AND CURRENT ROW) AS n5
          FROM silver.stg_world_bank_indicators)
        SELECT country_iso3, country_name, region_name, income_level_name, obs_year, gdp_current_usd,
          gdp_growth_pct,
          CASE WHEN gdp_5y_ago > 0 THEN (power(gdp_current_usd::DOUBLE / gdp_5y_ago::DOUBLE, 1.0/5) - 1) * 100 END
            AS gdp_cagr_5y_pct,
          CASE WHEN gdp_10y_ago > 0 THEN (power(gdp_current_usd::DOUBLE / gdp_10y_ago::DOUBLE, 1.0/10) - 1) * 100 END
            AS gdp_cagr_10y_pct,
          CASE WHEN n5 = 5 THEN sig END AS growth_volatility_5y_pct
        FROM w
        """
    )
    con.execute(
        """
        CREATE TABLE gold.fct_gdp_anomalies AS
        WITH base AS (SELECT country_iso3, country_name, region_name, income_level_name, obs_year, gdp_growth_pct
                      FROM silver.stg_world_bank_indicators WHERE gdp_growth_pct IS NOT NULL),
        r AS (SELECT *, avg(gdp_growth_pct) OVER w AS rolling_mean_growth_10y,
                     stddev_samp(gdp_growth_pct) OVER w AS rolling_std_growth_10y,
                     count(gdp_growth_pct) OVER w AS window_obs_count
              FROM base WINDOW w AS (PARTITION BY country_iso3 ORDER BY obs_year
                                     RANGE BETWEEN 10 PRECEDING AND 1 PRECEDING)),
        s AS (SELECT *, CASE WHEN window_obs_count >= 8 AND rolling_std_growth_10y > 0
                        THEN (gdp_growth_pct - rolling_mean_growth_10y) / rolling_std_growth_10y END AS z_score FROM r)
        SELECT *, abs(z_score) AS abs_z_score,
               coalesce(abs(z_score) > 2.5, false) AS is_macro_shock,
               CASE WHEN coalesce(abs(z_score) > 2.5, false) AND z_score > 0 THEN 'POSITIVE_SHOCK'
                    WHEN coalesce(abs(z_score) > 2.5, false) AND z_score < 0 THEN 'NEGATIVE_SHOCK'
                    ELSE 'NORMAL' END AS shock_direction
        FROM s
        """
    )
    con.close()


@pytest.fixture(scope="session")
def fixture_db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "macro_fixture.duckdb"
    build_fixture_db(path)
    return path


@pytest.fixture(scope="session")
def client(fixture_db_path):
    settings = Settings(db_path=fixture_db_path, pool_size=4, pool_acquire_timeout=5.0, log_level="WARNING")
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture()
def degraded_client(tmp_path):
    settings = Settings(db_path=tmp_path / "does_not_exist.duckdb", pool_retry_seconds=0.0, log_level="ERROR")
    with TestClient(create_app(settings)) as c:
        yield c
