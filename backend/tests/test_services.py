"""Pure-unit tests for analytics services (no database, no HTTP)."""
import numpy as np
import pytest

from backend.errors import UnprocessableError
from backend.services import macro_events, monte_carlo as mc
from backend.services.clustering import label_cluster, run_kmeans


def test_label_cluster_archetypes():
    assert label_cluster(1.0, 1.0, 0.0) == "High Growth / High Volatility Emerging Economies"
    assert label_cluster(-1.0, -1.0, 0.0) == "Low Growth / Low Volatility Mature Economies"
    assert label_cluster(-1.0, 1.0, 0.0) == "Low Growth / High Volatility Crisis-Prone Economies"
    assert label_cluster(0.0, 0.0, 2.0).endswith("Inflation-Prone Economies")


def test_events_most_specific_first():
    ev = macro_events.events_for("ARG", "Latin America & Caribbean", 2001)
    assert ev[0].id == "argentina_2001"
    assert macro_events.events_for("USA", "North America", 2015) == []
    assert macro_events.context_label([]) == "Idiosyncratic / unattributed shock"
    assert macro_events.events_for("MEX", "Latin America & Caribbean", 1982)[0].id == "lac_debt_1982"


def test_kmeans_handles_hyperinflation_outlier():
    rng = np.random.default_rng(0)
    rows = []
    for i in range(30):
        rows.append({"country_code": f"A{i:02d}"[:3].upper(), "country_name": f"C{i}", "region": "R",
                     "avg_growth_10y_pct": 2 + rng.normal(0, .3), "growth_volatility_pct": 1 + rng.normal(0, .1),
                     "avg_inflation_pct": 2 + rng.normal(0, .3)})
    rows.append({"country_code": "VEN", "country_name": "Venezuela", "region": "R",
                 "avg_growth_10y_pct": -8.0, "growth_volatility_pct": 12.0, "avg_inflation_pct": 65000.0})
    out = run_kmeans(rows, 2)
    ven = next(c for c in out["countries"] if c["country_code"] == "VEN")
    assert ven["avg_inflation_pct"] == 65000.0              # raw value preserved for display
    assert max(c["avg_inflation_pct"] for c in out["centroids"]) < 1000   # centroids are winsorized
    with pytest.raises(UnprocessableError):
        run_kmeans(rows[:3], 3)


def test_monte_carlo_parameter_estimation_and_bounds():
    years = np.arange(2000, 2025)
    growth = np.random.default_rng(1).normal(3, 1.5, size=25)
    p = mc.estimate_parameters(years, growth, recent_sigma=2.0)
    assert mc.PHI_MIN <= p["phi"] <= mc.PHI_MAX
    assert p["sigma"] == pytest.approx(0.5 * 2.0 + 0.5 * p["sigma_long"])
    with pytest.raises(UnprocessableError):
        mc.estimate_parameters(years[:5], growth[:5], None)


def test_monte_carlo_zero_volatility_history_uses_sigma_floor():
    years = np.arange(2000, 2015)
    out = mc.simulate(years, np.full(15, 2.0), None, 2014, 1e12, 5, 0.0, 0.0, 500, 1)
    assert out["params"]["sigma"] == mc.MIN_SIGMA
    assert out["summary"]["median_terminal_gdp_usd"] > 1e12
