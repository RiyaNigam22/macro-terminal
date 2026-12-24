"""API contract tests: status codes, validation, payload schemas, determinism, concurrency."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

P = "/api/v1"


# ------------------------------------------------------------------- health
def test_health_ok(client):
    r = client.get(f"{P}/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["data"]["countries"] == 15
    assert "X-Process-Time-Ms" in r.headers


def test_cors_preflight(client):
    r = client.options(
        f"{P}/countries",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_degraded_mode_when_database_missing(degraded_client):
    assert degraded_client.get(f"{P}/health").status_code == 503
    r = degraded_client.get(f"{P}/countries")
    assert r.status_code == 503
    assert r.json()["code"] == "database_unavailable"


# ---------------------------------------------------------------- countries
def test_list_countries_schema(client):
    r = client.get(f"{P}/countries")
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == len(body["countries"]) == 15
    first = body["countries"][0]
    assert set(first) == {"country_code", "country_name", "region", "income_level", "first_year", "last_year"}
    names = [c["country_name"] for c in body["countries"]]
    assert names == sorted(names)


def test_list_countries_region_filter(client):
    r = client.get(f"{P}/countries", params={"region": "south asia"})
    assert r.status_code == 200
    assert {c["country_code"] for c in r.json()["countries"]} == {"IND", "BGD"}


def test_comparison_happy_path(client):
    r = client.get(f"{P}/countries/comparison", params={"country_codes": "usa, CHN,IND", "start_year": 2000, "end_year": 2010})
    assert r.status_code == 200
    body = r.json()
    assert body["requested_codes"] == ["USA", "CHN", "IND"]
    assert body["missing_codes"] == []
    assert [c["country_code"] for c in body["countries"]] == ["USA", "CHN", "IND"]
    years = body["chart"]["years"]
    assert years == list(range(2000, 2011))
    for c in body["countries"]:
        assert [p["year"] for p in c["series"]] == years
        assert set(c["series"][0]) >= {
            "gdp_current_usd", "gdp_growth_pct", "gdp_cagr_5y_pct", "gdp_cagr_10y_pct", "growth_volatility_5y_pct"
        }
    for metric, per_country in body["chart"]["metrics"].items():
        for code, values in per_country.items():
            assert len(values) == len(years), (metric, code)
    # CAGR comes from gold, which needs pre-window history: 2000 has 10 years of back data
    usa_2000 = body["countries"][0]["series"][0]
    assert usa_2000["gdp_cagr_5y_pct"] is not None and usa_2000["gdp_cagr_10y_pct"] is not None


def test_comparison_respects_null_inflation(client):
    r = client.get(f"{P}/countries/comparison", params={"country_codes": "IND", "start_year": 1994, "end_year": 1996})
    series = {p["year"]: p for p in r.json()["countries"][0]["series"]}
    assert series[1995]["inflation_cpi_pct"] is None
    assert series[1994]["inflation_cpi_pct"] is not None


def test_comparison_partial_unknown_codes(client):
    r = client.get(f"{P}/countries/comparison", params={"country_codes": "USA,ZZZ"})
    assert r.status_code == 200
    body = r.json()
    assert body["missing_codes"] == ["ZZZ"]
    assert [c["country_code"] for c in body["countries"]] == ["USA"]


def test_comparison_deduplicates_codes(client):
    r = client.get(f"{P}/countries/comparison", params={"country_codes": "USA,usa,USA"})
    assert r.json()["requested_codes"] == ["USA"]


@pytest.mark.parametrize(
    "params, status",
    [
        ({"country_codes": "USA,DEU,JPN,FRA,CHN,IND"}, 422),            # > 5 countries
        ({"country_codes": "US"}, 422),                                  # not ISO-3
        ({"country_codes": "USA;DEU"}, 422),
        ({"country_codes": ",,,"}, 422),                                 # no codes
        ({"country_codes": "USA", "start_year": 2010, "end_year": 2000}, 422),
        ({"country_codes": "USA", "start_year": 1800}, 422),
        ({"country_codes": "USA", "end_year": "abc"}, 422),
        ({}, 422),                                                       # missing required param
        ({"country_codes": "ZZZ,YYY"}, 404),                             # none exist
    ],
)
def test_comparison_validation(client, params, status):
    assert client.get(f"{P}/countries/comparison", params=params).status_code == status


# ---------------------------------------------------------------- anomalies
def test_anomalies_default(client):
    r = client.get(f"{P}/analytics/anomalies")
    assert r.status_code == 200
    body = r.json()
    assert body["threshold"] == 2.5
    assert body["total_matches"] == len(body["shocks"]) > 0
    assert all(s["abs_z_score"] > 2.5 for s in body["shocks"])
    zs = [s["abs_z_score"] for s in body["shocks"]]
    assert zs == sorted(zs, reverse=True)
    assert sum(body["summary"]["by_direction"].values()) == body["total_matches"]


def test_anomalies_context_annotation(client):
    r = client.get(f"{P}/analytics/anomalies", params={"country_code": "USA", "start_year": 2020, "end_year": 2020})
    shocks = r.json()["shocks"]
    assert len(shocks) == 1
    s = shocks[0]
    assert s["direction"] == "NEGATIVE_SHOCK" and s["year"] == 2020
    assert s["context_label"] == "COVID-19 Pandemic Shock"
    assert s["context"][0]["scope"] == "global"

    r = client.get(f"{P}/analytics/anomalies", params={"country_code": "USA", "start_year": 2009, "end_year": 2009})
    assert r.json()["shocks"][0]["context_label"] == "Global Financial Crisis"


def test_anomalies_threshold_monotonic(client):
    low = client.get(f"{P}/analytics/anomalies", params={"threshold": 1.5}).json()["total_matches"]
    high = client.get(f"{P}/analytics/anomalies", params={"threshold": 4.0}).json()["total_matches"]
    assert low >= high


def test_anomalies_direction_and_limit(client):
    r = client.get(f"{P}/analytics/anomalies", params={"direction": "negative", "limit": 3})
    body = r.json()
    assert body["returned"] == len(body["shocks"]) == 3
    assert body["total_matches"] >= 3
    assert all(s["z_score"] < 0 for s in body["shocks"])


@pytest.mark.parametrize(
    "params, status",
    [
        ({"country_code": "ZZZ"}, 404),
        ({"country_code": "US"}, 422),
        ({"threshold": 0.1}, 422),
        ({"threshold": 50}, 422),
        ({"direction": "sideways"}, 422),
        ({"limit": 0}, 422),
        ({"start_year": 2020, "end_year": 2010}, 422),
    ],
)
def test_anomalies_validation(client, params, status):
    assert client.get(f"{P}/analytics/anomalies", params=params).status_code == status


def test_event_catalogue(client):
    r = client.get(f"{P}/analytics/events")
    assert r.status_code == 200
    ids = {e["id"] for e in r.json()}
    assert {"gfc_2008", "covid_2020"} <= ids


# --------------------------------------------------------------- clustering
def test_clustering_default_k4(client):
    r = client.get(f"{P}/analytics/clustering")
    assert r.status_code == 200
    body = r.json()
    assert body["k"] == 4 and len(body["centroids"]) == 4
    assert body["n_countries"] == len(body["countries"]) == 14      # SHT excluded: too little history
    assert "SHT" not in {c["country_code"] for c in body["countries"]}
    assert sum(c["size"] for c in body["centroids"]) == 14
    assert {c["cluster_id"] for c in body["countries"]} == {0, 1, 2, 3}
    labels = [c["label"] for c in body["centroids"]]
    assert len(set(labels)) == 4
    growth = [c["avg_growth_10y_pct"] for c in body["centroids"]]
    assert growth == sorted(growth, reverse=True)                   # cluster 0 = highest growth
    assert -1 <= body["metrics"]["silhouette"] <= 1
    assert body["window_start_year"] == body["as_of_year"] - 9


def test_clustering_is_deterministic(client):
    a = client.get(f"{P}/analytics/clustering", params={"k": 3}).json()
    b = client.get(f"{P}/analytics/clustering", params={"k": 3}).json()
    assert a["countries"] == b["countries"]


def test_clustering_separates_distinct_archetypes(client):
    body = client.get(f"{P}/analytics/clustering", params={"k": 4}).json()
    cl = {c["country_code"]: c["cluster_id"] for c in body["countries"]}
    assert cl["ARG"] != cl["USA"]            # 35% inflation / 5 pp sigma vs a stable developed economy
    assert cl["USA"] == cl["DEU"] == cl["FRA"]


@pytest.mark.parametrize("params, status", [
    ({"k": 1}, 422), ({"k": 11}, 422), ({"k": "x"}, 422),
    ({"k": 14}, 422),                       # k >= number of eligible countries
    ({"window_years": 2}, 422),
    ({"as_of_year": 1950}, 422),
    ({"as_of_year": 1992}, 422),            # window too early: not enough eligible countries
])
def test_clustering_validation(client, params, status):
    assert client.get(f"{P}/analytics/clustering", params=params).status_code == status


# -------------------------------------------------------------- monte carlo
BASE = {"country_code": "USA", "horizon_years": 10, "tariff_impact_pct": -0.5,
        "interest_rate_shock_pct": 1.0, "num_simulations": 1000, "seed": 123}


def test_monte_carlo_schema_and_ordering(client):
    r = client.post(f"{P}/simulation/monte-carlo", json=BASE)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["country_code"] == "USA" and b["num_simulations"] == 1000
    assert b["base_year"] == 2024 and len(b["years"]) == 10 and b["years"][0] == 2025
    for block in ("gdp_projection_usd", "growth_projection_pct"):
        paths = b[block]
        assert set(paths) == {"p10", "p50", "p80", "p95"}
        assert all(len(v) == 10 for v in paths.values())
        for i in range(10):
            assert paths["p10"][i] <= paths["p50"][i] <= paths["p80"][i] <= paths["p95"][i]
    # uncertainty fans out over the horizon
    g = b["gdp_projection_usd"]
    assert (g["p95"][-1] - g["p10"][-1]) > (g["p95"][0] - g["p10"][0])
    assert len(b["baseline_median_gdp_usd"]) == 10
    assert len(b["history"]) == 15 and b["model"]["history_observations"] == 25
    assert 0 <= b["model"]["ar1_persistence"] <= 0.8
    assert 0 <= b["summary"]["prob_any_recession_year"] <= 1


def test_monte_carlo_seed_reproducible_and_unseeded_varies(client):
    a = client.post(f"{P}/simulation/monte-carlo", json=BASE).json()
    b = client.post(f"{P}/simulation/monte-carlo", json=BASE).json()
    assert a["gdp_projection_usd"] == b["gdp_projection_usd"]
    c = client.post(f"{P}/simulation/monte-carlo", json={**BASE, "seed": None}).json()
    d = client.post(f"{P}/simulation/monte-carlo", json={**BASE, "seed": None}).json()
    assert c["gdp_projection_usd"] != d["gdp_projection_usd"]


def test_monte_carlo_scenarios_move_in_expected_direction(client):
    neutral = client.post(f"{P}/simulation/monte-carlo", json={**BASE, "tariff_impact_pct": 0, "interest_rate_shock_pct": 0}).json()
    tariff = client.post(f"{P}/simulation/monte-carlo", json={**BASE, "tariff_impact_pct": -1.0, "interest_rate_shock_pct": 0}).json()
    hike = client.post(f"{P}/simulation/monte-carlo", json={**BASE, "tariff_impact_pct": 0, "interest_rate_shock_pct": 3.0}).json()
    assert neutral["summary"]["scenario_impact_on_median_terminal_gdp_pct"] == 0
    assert tariff["gdp_projection_usd"]["p50"][-1] < neutral["gdp_projection_usd"]["p50"][-1]
    assert hike["gdp_projection_usd"]["p50"][-1] < neutral["gdp_projection_usd"]["p50"][-1]
    assert tariff["summary"]["scenario_impact_on_median_terminal_gdp_pct"] < 0
    # a 1pp/yr tariff drag over 10y is about -9.6% on the level (same random draws)
    assert -11 < tariff["summary"]["scenario_impact_on_median_terminal_gdp_pct"] < -8


def test_monte_carlo_defaults_and_lowercase_code(client):
    r = client.post(f"{P}/simulation/monte-carlo", json={"country_code": "usa"})
    assert r.status_code == 200
    b = r.json()
    assert b["horizon_years"] == 10 and b["num_simulations"] == 1000 and b["country_code"] == "USA"


@pytest.mark.parametrize(
    "payload, status",
    [
        ({"country_code": "ZZZ"}, 404),
        ({"country_code": "SHT"}, 422),                                    # < 10 years of history
        ({"country_code": "US"}, 422),
        ({}, 422),
        ({"country_code": "USA", "horizon_years": 0}, 422),
        ({"country_code": "USA", "horizon_years": 31}, 422),
        ({"country_code": "USA", "num_simulations": 50}, 422),
        ({"country_code": "USA", "num_simulations": 10**6}, 422),
        ({"country_code": "USA", "tariff_impact_pct": 99}, 422),
        ({"country_code": "USA", "interest_rate_shock_pct": "high"}, 422),
        ({"country_code": "USA", "surprise_field": 1}, 422),              # extra=forbid
    ],
)
def test_monte_carlo_validation(client, payload, status):
    assert client.post(f"{P}/simulation/monte-carlo", json=payload).status_code == status


def test_monte_carlo_get_not_allowed(client):
    assert client.get(f"{P}/simulation/monte-carlo").status_code == 405


# -------------------------------------------------------------- concurrency
def test_concurrent_requests_share_pool(client):
    def hit(i: int) -> int:
        if i % 3 == 0:
            return client.get(f"{P}/countries").status_code
        if i % 3 == 1:
            return client.get(f"{P}/countries/comparison", params={"country_codes": "USA,IND"}).status_code
        return client.get(f"{P}/analytics/anomalies").status_code

    with ThreadPoolExecutor(max_workers=24) as pool:
        codes = list(pool.map(hit, range(96)))
    assert codes.count(200) == 96


def test_pool_recovers_after_sql_error(fixture_db_path):
    from backend.db import DuckDBPool
    import duckdb

    pool = DuckDBPool(fixture_db_path, size=1, acquire_timeout=2)
    pool.open()
    try:
        with pytest.raises(duckdb.Error):
            pool.query("SELECT * FROM table_that_does_not_exist")
        assert pool.scalar("SELECT 42") == 42        # the single cursor was replaced, not lost
    finally:
        pool.close()
