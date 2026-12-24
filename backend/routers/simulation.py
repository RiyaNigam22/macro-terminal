from __future__ import annotations

import numpy as np
from fastapi import APIRouter, Depends

from backend import repository
from backend.db import DuckDBPool
from backend.dependencies import get_pool
from backend.errors import NotFoundError, UnprocessableError
from backend.schemas import MonteCarloRequest, MonteCarloResponse
from backend.services import monte_carlo as mc

router = APIRouter(prefix="/simulation", tags=["simulation"])


@router.post("/monte-carlo", response_model=MonteCarloResponse, summary="Stochastic GDP projection with scenario shocks")
def monte_carlo(payload: MonteCarloRequest, pool: DuckDBPool = Depends(get_pool)) -> MonteCarloResponse:
    code = payload.country_code
    meta = repository.get_countries_by_codes(pool, [code]).get(code)
    if meta is None:
        raise NotFoundError(f"Country '{code}' not found in the dataset.")

    history = repository.fetch_growth_history(pool, code, mc.LOOKBACK_YEARS)
    latest_gdp = repository.fetch_latest_gdp(pool, code)
    if latest_gdp is None:
        raise UnprocessableError(f"No GDP level observations available for {code}.")
    if len(history) < mc.MIN_HISTORY:
        raise UnprocessableError(
            f"Need at least {mc.MIN_HISTORY} years of GDP growth history for {code}; found {len(history)}."
        )
    recent_sigma = repository.fetch_latest_volatility(pool, code)

    years = np.array([h["year"] for h in history], dtype=int)
    growth = np.array([h["gdp_growth_pct"] for h in history], dtype=float)
    result = mc.simulate(
        years=years, growth=growth, recent_sigma=recent_sigma,
        base_year=int(latest_gdp["year"]), base_gdp=float(latest_gdp["gdp_current_usd"]),
        horizon=payload.horizon_years, tariff=payload.tariff_impact_pct,
        rate=payload.interest_rate_shock_pct, n_sims=payload.num_simulations, seed=payload.seed,
    )
    p = result["params"]
    return MonteCarloResponse(
        country_code=code,
        country_name=meta["country_name"],
        base_year=int(latest_gdp["year"]),
        base_gdp_usd=float(latest_gdp["gdp_current_usd"]),
        horizon_years=payload.horizon_years,
        num_simulations=payload.num_simulations,
        seed=payload.seed,
        years=result["years"],
        gdp_projection_usd=result["gdp_projection_usd"],
        growth_projection_pct=result["growth_projection_pct"],
        baseline_median_gdp_usd=result["baseline_median_gdp_usd"],
        summary=result["summary"],
        model={
            "distribution": f"Student-t (df={mc.STUDENT_T_DF}) innovations, AR(1) growth dynamics",
            "history_window_years": mc.LOOKBACK_YEARS,
            "history_observations": len(history),
            "mean_growth_pct": round(p["mu"], 4),
            "sigma_long_run_pct": round(p["sigma_long"], 4),
            "sigma_recent_5y_pct": None if p["sigma_recent"] is None else round(p["sigma_recent"], 4),
            "sigma_used_pct": round(p["sigma"], 4),
            "ar1_persistence": round(p["phi"], 4),
            "last_observed_growth_pct": round(p["last_growth"], 4),
            "tariff_impact_pct": payload.tariff_impact_pct,
            "interest_rate_shock_pct": payload.interest_rate_shock_pct,
            "rate_growth_sensitivity": mc.RATE_GROWTH_SENSITIVITY,
            "rate_shock_decay": mc.RATE_SHOCK_DECAY,
            "rate_vol_uplift": mc.RATE_VOL_UPLIFT,
            "notes": [
                "Growth is real; it is applied to the latest nominal GDP level (constant-price extrapolation in current US$).",
                "Tariff impact is a persistent pp/yr shift in trend growth; the rate shock is transitory and decays geometrically.",
                "Percentiles are computed independently per year across simulated paths.",
            ],
        },
        history=repository.fetch_gdp_history(pool, code, 15),
    )
