"""
Monte Carlo GDP projection.

Model (annual real growth g_t, %):
    g_t = m_t + d_t,          d_t = phi * d_{t-1} + eps_t,      d_0 = g_last - mu
    m_t = mu + tariff - beta * rate_shock * decay^(t-1)
    eps_t ~ scaled Student-t(df) with variance sigma_eps^2, sigma_eps = sigma * sqrt(1 - phi^2) * vol_mult

* mu / phi: mean and AR(1) persistence estimated from the last LOOKBACK_YEARS of history.
* sigma: blend of long-run sigma and the latest 5Y rolling sigma (gold mart fct_gdp_cagr_volatility).
* Student-t innovations give fat tails (crisis years), unit-variance scaled so sigma keeps its meaning.
* tariff_impact_pct: persistent shift in trend growth (pp/yr), applied to every forecast year.
* interest_rate_shock_pct: transitory growth drag (beta pp per 1pp shock, halving-ish decay) and a
  volatility uplift proportional to |shock|.
* Growth is real; it is applied to the latest nominal GDP level, so trajectories are constant-price
  extrapolations expressed in current US$ (inflation and FX are not modelled).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from backend.errors import UnprocessableError

LOOKBACK_YEARS = 25
MIN_HISTORY = 10
MIN_SIGMA = 0.5
SIGMA_RECENT_WEIGHT = 0.5
STUDENT_T_DF = 6
PHI_MIN, PHI_MAX = 0.0, 0.8
GROWTH_FLOOR, GROWTH_CAP = -50.0, 50.0
RATE_GROWTH_SENSITIVITY = 0.5   # pp of growth lost in year 1 per 1pp rate shock
RATE_SHOCK_DECAY = 0.6          # share of the effect surviving each subsequent year
RATE_VOL_UPLIFT = 0.10          # +10% sigma per 1pp |rate shock|
PERCENTILES = (("p10", 10), ("p50", 50), ("p80", 80), ("p95", 95))


def estimate_parameters(years: np.ndarray, growth: np.ndarray, recent_sigma: float | None) -> dict[str, float | None]:
    if len(growth) < MIN_HISTORY:
        raise UnprocessableError(
            f"Need at least {MIN_HISTORY} years of GDP growth history; found {len(growth)}."
        )
    mu = float(np.mean(growth))
    sigma_long = float(np.std(growth, ddof=1))
    recent_ok = recent_sigma is not None and math.isfinite(recent_sigma) and recent_sigma > 0
    sigma_recent = float(recent_sigma) if recent_ok else None
    blended = SIGMA_RECENT_WEIGHT * sigma_recent + (1 - SIGMA_RECENT_WEIGHT) * sigma_long if recent_ok else sigma_long
    sigma = max(MIN_SIGMA, blended)

    consecutive = np.diff(years) == 1
    x = (growth[:-1] - mu)[consecutive]
    y = (growth[1:] - mu)[consecutive]
    denom = float(np.dot(x, x))
    phi = float(np.dot(x, y) / denom) if len(x) >= 5 and denom > 0 else 0.0
    phi = min(PHI_MAX, max(PHI_MIN, phi))
    return {
        "mu": mu, "sigma_long": sigma_long, "sigma_recent": sigma_recent, "sigma": sigma,
        "phi": phi, "last_growth": float(growth[-1]),
    }


def _paths(
    std_draws: np.ndarray, params: dict[str, Any], base_gdp: float,
    tariff: float, rate: float,
) -> tuple[np.ndarray, np.ndarray]:
    n, horizon = std_draws.shape
    t = np.arange(horizon)
    drift = params["mu"] + tariff - RATE_GROWTH_SENSITIVITY * rate * RATE_SHOCK_DECAY ** t
    vol_mult = 1.0 + RATE_VOL_UPLIFT * abs(rate)
    sigma_eps = params["sigma"] * math.sqrt(1.0 - params["phi"] ** 2) * vol_mult
    shocks = std_draws * sigma_eps

    dev = np.empty_like(shocks)
    prev = np.full(n, params["last_growth"] - params["mu"])
    for i in range(horizon):
        prev = params["phi"] * prev + shocks[:, i]
        dev[:, i] = prev
    growth = np.clip(drift[None, :] + dev, GROWTH_FLOOR, GROWTH_CAP)
    levels = base_gdp * np.cumprod(1.0 + growth / 100.0, axis=1)
    return growth, levels


def _percentile_block(matrix: np.ndarray, decimals: int) -> dict[str, list[float]]:
    qs = np.percentile(matrix, [p for _, p in PERCENTILES], axis=0)
    return {name: np.round(qs[i], decimals).tolist() for i, (name, _) in enumerate(PERCENTILES)}


def simulate(
    years: np.ndarray, growth: np.ndarray, recent_sigma: float | None,
    base_year: int, base_gdp: float, horizon: int,
    tariff: float, rate: float, n_sims: int, seed: int | None,
) -> dict[str, Any]:
    if not (base_gdp > 0 and math.isfinite(base_gdp)):
        raise UnprocessableError("Latest GDP level is missing or non-positive; cannot project.")
    params = estimate_parameters(years, growth, recent_sigma)

    rng = np.random.default_rng(seed)
    scale = math.sqrt((STUDENT_T_DF - 2) / STUDENT_T_DF)
    std_draws = rng.standard_t(STUDENT_T_DF, size=(n_sims, horizon)) * scale

    growth_sim, levels = _paths(std_draws, params, base_gdp, tariff, rate)
    _, base_levels = _paths(std_draws, params, base_gdp, 0.0, 0.0)   # same draws, no scenario

    gdp_pct = _percentile_block(levels, 2)
    growth_pct = _percentile_block(growth_sim, 4)
    baseline_median = np.round(np.percentile(base_levels, 50, axis=0), 2).tolist()

    median_terminal = float(gdp_pct["p50"][-1])
    baseline_terminal = float(baseline_median[-1])
    return {
        "years": [base_year + i for i in range(1, horizon + 1)],
        "gdp_projection_usd": gdp_pct,
        "growth_projection_pct": growth_pct,
        "baseline_median_gdp_usd": baseline_median,
        "summary": {
            "median_terminal_gdp_usd": median_terminal,
            "median_implied_cagr_pct": round(((median_terminal / base_gdp) ** (1.0 / horizon) - 1.0) * 100.0, 4),
            "prob_terminal_below_base": round(float(np.mean(levels[:, -1] < base_gdp)), 4),
            "prob_any_recession_year": round(float(np.mean((growth_sim < 0).any(axis=1))), 4),
            "baseline_median_terminal_gdp_usd": baseline_terminal,
            "scenario_impact_on_median_terminal_gdp_pct": round((median_terminal / baseline_terminal - 1.0) * 100.0, 4),
        },
        "params": params,
    }
