from __future__ import annotations

from collections import Counter
from typing import Literal

from fastapi import APIRouter, Depends, Query

from backend import repository
from backend.db import DuckDBPool
from backend.dependencies import get_pool
from backend.errors import NotFoundError, UnprocessableError
from backend.schemas import AnomalyResponse, ClusteringResponse, MacroEventCatalogItem
from backend.services import macro_events
from backend.services.clustering import FEATURES, run_kmeans
from backend.services.validation import normalize_iso3, validate_year_range

router = APIRouter(prefix="/analytics", tags=["analytics"])

MIN_GROWTH_OBS = 7
MIN_INFLATION_OBS = 5


@router.get("/anomalies", response_model=AnomalyResponse, summary="Macroeconomic shocks (|Z| > threshold)")
def anomalies(
    country_code: str | None = Query(default=None, description="ISO-3 code; omit for all countries."),
    threshold: float = Query(default=2.5, ge=0.5, le=10.0, description="Minimum |Z-score|."),
    start_year: int | None = Query(default=None, ge=1960, le=2100),
    end_year: int | None = Query(default=None, ge=1960, le=2100),
    direction: Literal["positive", "negative"] | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=5000),
    pool: DuckDBPool = Depends(get_pool),
) -> AnomalyResponse:
    validate_year_range(start_year, end_year)
    code = normalize_iso3(country_code) if country_code else None
    if code and code not in repository.get_countries_by_codes(pool, [code]):
        raise NotFoundError(f"Country '{code}' not found in the dataset.")

    rows = repository.fetch_anomalies(pool, threshold, code, start_year, end_year, direction)

    shocks = []
    by_direction: Counter[str] = Counter()
    by_year: Counter[int] = Counter()
    by_context: Counter[str] = Counter()
    for r in rows:
        events = macro_events.events_for(r["country_code"], r["region"], int(r["year"]))
        label = macro_events.context_label(events)
        direction_label = "POSITIVE_SHOCK" if r["z_score"] > 0 else "NEGATIVE_SHOCK"
        by_direction[direction_label] += 1
        by_year[int(r["year"])] += 1
        by_context[label] += 1
        shocks.append(
            {
                **{k: r[k] for k in (
                    "country_code", "country_name", "region", "year", "gdp_growth_pct",
                    "rolling_mean_growth_10y", "rolling_std_growth_10y", "z_score", "abs_z_score")},
                "direction": direction_label,
                "context_label": label,
                "context": [
                    {"id": e.id, "name": e.name, "scope": e.scope, "description": e.description} for e in events
                ],
            }
        )

    return AnomalyResponse(
        threshold=threshold,
        country_code=code,
        total_matches=len(shocks),
        returned=min(len(shocks), limit),
        shocks=shocks[:limit],
        summary={
            "by_direction": dict(by_direction),
            "by_year": [{"year": y, "count": c} for y, c in sorted(by_year.items())],
            "by_context": dict(by_context.most_common()),
        },
    )


@router.get("/events", response_model=list[MacroEventCatalogItem], summary="Macro event catalogue used for annotation")
def event_catalogue() -> list[MacroEventCatalogItem]:
    return [
        MacroEventCatalogItem(
            id=e.id, name=e.name, scope=e.scope, description=e.description,
            start_year=e.start_year, end_year=e.end_year,
            regions=list(e.regions), countries=list(e.countries),
        )
        for e in macro_events.EVENTS
    ]


@router.get("/clustering", response_model=ClusteringResponse, summary="K-Means country archetypes")
def clustering(
    k: int = Query(default=4, ge=2, le=10, description="Number of clusters."),
    window_years: int = Query(default=10, ge=5, le=20, description="Feature window length in years."),
    as_of_year: int | None = Query(default=None, ge=1960, le=2100, description="Last year of the window (default: latest well-covered year)."),
    pool: DuckDBPool = Depends(get_pool),
) -> ClusteringResponse:
    min_growth = min(MIN_GROWTH_OBS, window_years)
    min_infl = min(MIN_INFLATION_OBS, window_years)
    as_of, rows = repository.fetch_clustering_features(pool, window_years, as_of_year, min_growth, min_infl)
    if as_of is None or not rows:
        raise UnprocessableError("No countries have enough data to build clustering features.")

    result = run_kmeans(rows, k)
    return ClusteringResponse(
        k=k,
        as_of_year=as_of,
        window_start_year=as_of - window_years + 1,
        window_years=window_years,
        n_countries=len(rows),
        features=list(FEATURES),
        **result,
    )
