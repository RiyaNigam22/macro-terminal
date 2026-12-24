"""Pydantic response / request models (the public API contract)."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ISO3_RE = re.compile(r"^[A-Z]{3}$")


# ------------------------------------------------------------------ countries
class CountrySummary(BaseModel):
    country_code: str = Field(description="ISO 3166-1 alpha-3")
    country_name: str
    region: str | None = None
    income_level: str | None = None
    first_year: int
    last_year: int


class CountryListResponse(BaseModel):
    count: int
    countries: list[CountrySummary]


class TimeSeriesPoint(BaseModel):
    year: int
    gdp_current_usd: float | None = None
    gdp_growth_pct: float | None = None
    inflation_cpi_pct: float | None = None
    trade_pct_gdp: float | None = None
    gdp_cagr_5y_pct: float | None = None
    gdp_cagr_10y_pct: float | None = None
    growth_volatility_5y_pct: float | None = None


class CountrySeries(BaseModel):
    country_code: str
    country_name: str
    region: str | None = None
    series: list[TimeSeriesPoint]


class ChartData(BaseModel):
    """Column-oriented layout: `metrics[metric][country_code][i]` aligns with `years[i]`."""

    years: list[int]
    metrics: dict[str, dict[str, list[float | None]]]


class ComparisonResponse(BaseModel):
    start_year: int | None
    end_year: int | None
    requested_codes: list[str]
    missing_codes: list[str]
    countries: list[CountrySeries]
    chart: ChartData


# ------------------------------------------------------------------ anomalies
class MacroContext(BaseModel):
    id: str
    name: str
    scope: Literal["global", "regional", "country"]
    description: str


class ShockEvent(BaseModel):
    country_code: str
    country_name: str
    region: str | None = None
    year: int
    gdp_growth_pct: float
    rolling_mean_growth_10y: float | None = None
    rolling_std_growth_10y: float | None = None
    z_score: float
    abs_z_score: float
    direction: Literal["POSITIVE_SHOCK", "NEGATIVE_SHOCK"]
    context_label: str
    context: list[MacroContext]


class YearCount(BaseModel):
    year: int
    count: int


class AnomalySummary(BaseModel):
    by_direction: dict[str, int]
    by_year: list[YearCount]
    by_context: dict[str, int]


class AnomalyResponse(BaseModel):
    threshold: float
    country_code: str | None
    total_matches: int
    returned: int
    shocks: list[ShockEvent]
    summary: AnomalySummary = Field(description="Computed over ALL matches, not just the returned page.")


class MacroEventCatalogItem(MacroContext):
    start_year: int
    end_year: int
    regions: list[str]
    countries: list[str]


# ----------------------------------------------------------------- clustering
class ClusterCountry(BaseModel):
    country_code: str
    country_name: str
    region: str | None = None
    cluster_id: int
    cluster_label: str
    avg_growth_10y_pct: float
    growth_volatility_pct: float
    avg_inflation_pct: float
    latest_gdp_usd: float | None = None
    distance_to_centroid: float = Field(description="Euclidean distance in standardised feature space")


class ClusterCentroid(BaseModel):
    cluster_id: int
    label: str
    description: str
    size: int
    avg_growth_10y_pct: float
    growth_volatility_pct: float
    avg_inflation_pct: float
    example_countries: list[str]


class ClusteringMetrics(BaseModel):
    inertia: float
    silhouette: float | None = None


class ClusteringResponse(BaseModel):
    k: int
    as_of_year: int
    window_start_year: int
    window_years: int
    n_countries: int
    features: list[str]
    preprocessing: dict[str, str]
    metrics: ClusteringMetrics
    centroids: list[ClusterCentroid]
    countries: list[ClusterCountry]


# ---------------------------------------------------------------- monte carlo
class MonteCarloRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    country_code: str = Field(description="ISO-3 code, e.g. USA")
    horizon_years: int = Field(default=10, ge=1, le=30)
    tariff_impact_pct: float = Field(
        default=0.0, ge=-10.0, le=10.0,
        description="Persistent shift in annual real GDP growth, percentage points per year.",
    )
    interest_rate_shock_pct: float = Field(
        default=0.0, ge=-10.0, le=10.0,
        description="Policy-rate shock in percentage points; a hike drags growth with decaying effect.",
    )
    num_simulations: int = Field(default=1000, ge=100, le=20000)
    seed: int | None = Field(default=None, ge=0, description="Set for reproducible results.")

    @field_validator("country_code")
    @classmethod
    def _iso3(cls, v: str) -> str:
        v = v.strip().upper()
        if not ISO3_RE.match(v):
            raise ValueError("country_code must be a 3-letter ISO-3 code")
        return v


class PercentilePaths(BaseModel):
    p10: list[float]
    p50: list[float]
    p80: list[float]
    p95: list[float]


class HistoryPoint(BaseModel):
    year: int
    gdp_current_usd: float | None = None
    gdp_growth_pct: float | None = None


class SimulationModel(BaseModel):
    distribution: str
    history_window_years: int
    history_observations: int
    mean_growth_pct: float
    sigma_long_run_pct: float
    sigma_recent_5y_pct: float | None
    sigma_used_pct: float
    ar1_persistence: float
    last_observed_growth_pct: float
    tariff_impact_pct: float
    interest_rate_shock_pct: float
    rate_growth_sensitivity: float
    rate_shock_decay: float
    rate_vol_uplift: float
    notes: list[str]


class SimulationSummary(BaseModel):
    median_terminal_gdp_usd: float
    median_implied_cagr_pct: float
    prob_terminal_below_base: float
    prob_any_recession_year: float
    baseline_median_terminal_gdp_usd: float
    scenario_impact_on_median_terminal_gdp_pct: float


class MonteCarloResponse(BaseModel):
    country_code: str
    country_name: str
    base_year: int
    base_gdp_usd: float
    horizon_years: int
    num_simulations: int
    seed: int | None
    years: list[int]
    gdp_projection_usd: PercentilePaths
    growth_projection_pct: PercentilePaths
    baseline_median_gdp_usd: list[float]
    summary: SimulationSummary
    model: SimulationModel
    history: list[HistoryPoint]
