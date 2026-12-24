"""Shapes comparison query rows into per-country series plus a chart-ready aligned matrix."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

METRICS = (
    "gdp_current_usd", "gdp_growth_pct", "inflation_cpi_pct", "trade_pct_gdp",
    "gdp_cagr_5y_pct", "gdp_cagr_10y_pct", "growth_volatility_5y_pct",
)


def build_comparison(
    codes: list[str],
    found: dict[str, dict[str, Any]],
    rows: list[dict[str, Any]],
    start_year: int | None,
    end_year: int | None,
) -> dict[str, Any]:
    by_country: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_country[r["country_code"]].append(r)

    years = sorted({int(r["year"]) for r in rows})
    year_index = {y: i for i, y in enumerate(years)}

    countries = []
    for code in codes:
        if code not in found:
            continue
        meta = found[code]
        series = [{"year": int(r["year"]), **{m: r.get(m) for m in METRICS}} for r in by_country.get(code, [])]
        countries.append(
            {"country_code": code, "country_name": meta["country_name"], "region": meta["region"], "series": series}
        )

    metrics: dict[str, dict[str, list[float | None]]] = {m: {} for m in METRICS}
    for c in countries:
        for m in METRICS:
            column: list[float | None] = [None] * len(years)
            for point in c["series"]:
                column[year_index[point["year"]]] = point[m]
            metrics[m][c["country_code"]] = column

    return {
        "start_year": start_year if start_year is not None else (years[0] if years else None),
        "end_year": end_year if end_year is not None else (years[-1] if years else None),
        "requested_codes": codes,
        "missing_codes": [c for c in codes if c not in found],
        "countries": countries,
        "chart": {"years": years, "metrics": metrics},
    }
