"""K-Means clustering of countries on (10Y avg growth, growth sigma, avg inflation)."""
from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from backend.errors import UnprocessableError

FEATURES = ("avg_growth_10y_pct", "growth_volatility_pct", "avg_inflation_pct")
WINSOR_LOW, WINSOR_HIGH = 2.5, 97.5   # percentiles; tames hyperinflation outliers
LEVEL_Z = 0.4                          # |centroid z| beyond this => "High"/"Low"
RANDOM_STATE = 42
N_INIT = 10


def _level(z: float) -> str:
    if z >= LEVEL_Z:
        return "H"
    if z <= -LEVEL_Z:
        return "L"
    return "M"


def label_cluster(z_growth: float, z_vol: float, z_infl: float) -> str:
    """Rule-based archetype name derived from a centroid's standardised coordinates."""
    g, v, i = _level(z_growth), _level(z_vol), _level(z_infl)
    growth = {"H": "High Growth", "M": "Moderate Growth", "L": "Low Growth"}[g]
    vol = {"H": "High Volatility", "M": "Moderate Volatility", "L": "Low Volatility"}[v]
    if i == "H":
        suffix = "Inflation-Prone Economies"
    elif g == "H":
        suffix = "Emerging Economies"
    elif g == "L" and v == "H":
        suffix = "Crisis-Prone Economies"
    elif g == "L" and v == "L":
        suffix = "Mature Economies"
    else:
        suffix = "Transitioning Economies"
    return f"{growth} / {vol} {suffix}"


def describe_cluster(label: str, growth: float, vol: float, infl: float, size: int) -> str:
    return (
        f"{size} countries averaging {growth:.1f}% real growth with a {vol:.1f} pp growth sigma "
        f"and {infl:.1f}% inflation."
    )


def run_kmeans(rows: list[dict[str, Any]], k: int) -> dict[str, Any]:
    n = len(rows)
    if n <= k:
        raise UnprocessableError(
            f"Only {n} countries have complete features for this window; k must be smaller than {n}."
        )
    raw = np.array([[r[f] for f in FEATURES] for r in rows], dtype=float)
    if not np.isfinite(raw).all():
        raise UnprocessableError("Feature matrix contains non-finite values.")
    if len(np.unique(raw.round(9), axis=0)) < k:
        raise UnprocessableError("Fewer distinct feature vectors than requested clusters.")

    # nearest-rank (not interpolated) bounds: a lone outlier can never drag the bound toward itself
    lo, hi = np.percentile(raw, [WINSOR_LOW, WINSOR_HIGH], axis=0, method="nearest")
    clipped = np.clip(raw, lo, hi)
    scaler = StandardScaler()
    scaled = scaler.fit_transform(clipped)

    km = KMeans(n_clusters=k, n_init=N_INIT, random_state=RANDOM_STATE)
    raw_labels = km.fit_predict(scaled)

    # Deterministic ids: cluster 0 = highest-growth centroid.
    centroids_orig = scaler.inverse_transform(km.cluster_centers_)
    order = np.argsort(-centroids_orig[:, 0], kind="stable")
    remap = {int(old): new for new, old in enumerate(order)}
    labels = np.array([remap[int(x)] for x in raw_labels])
    centers_scaled = km.cluster_centers_[order]
    centers_orig = centroids_orig[order]

    names: list[str] = []
    for cid in range(k):
        name = label_cluster(*centers_scaled[cid])
        if name in names:
            name = f"{name} (Cluster {cid})"
        names.append(name)

    sil = None
    if 2 <= k < n:
        sil = float(silhouette_score(scaled, labels))

    distances = np.linalg.norm(scaled - centers_scaled[labels], axis=1)

    countries = []
    for idx, row in enumerate(rows):
        cid = int(labels[idx])
        gdp_val = row.get("latest_gdp_usd")
        countries.append(
            {
                "country_code": row["country_code"],
                "country_name": row["country_name"],
                "region": row["region"],
                "cluster_id": cid,
                "cluster_label": names[cid],
                "avg_growth_10y_pct": round(float(raw[idx, 0]), 4),
                "growth_volatility_pct": round(float(raw[idx, 1]), 4),
                "avg_inflation_pct": round(float(raw[idx, 2]), 4),
                "latest_gdp_usd": None if gdp_val is None else round(float(gdp_val), 2),
                "distance_to_centroid": round(float(distances[idx]), 4),
            }
        )

    centroids = []
    for cid in range(k):
        members = [c for c in countries if c["cluster_id"] == cid]
        members.sort(key=lambda c: c["distance_to_centroid"])
        g, v, i = (float(x) for x in centers_orig[cid])
        centroids.append(
            {
                "cluster_id": cid,
                "label": names[cid],
                "description": describe_cluster(names[cid], g, v, i, len(members)),
                "size": len(members),
                "avg_growth_10y_pct": round(g, 4),
                "growth_volatility_pct": round(v, 4),
                "avg_inflation_pct": round(i, 4),
                "example_countries": [m["country_name"] for m in members[:5]],
            }
        )

    countries.sort(key=lambda c: (c["cluster_id"], c["distance_to_centroid"]))
    return {
        "centroids": centroids,
        "countries": countries,
        "metrics": {"inertia": round(float(km.inertia_), 4), "silhouette": None if sil is None else round(sil, 4)},
        "preprocessing": {
            "winsorization": f"each feature clipped to the {WINSOR_LOW}th-{WINSOR_HIGH}th percentile across countries",
            "scaling": "StandardScaler (zero mean, unit variance)",
            "algorithm": f"KMeans(n_init={N_INIT}, random_state={RANDOM_STATE})",
            "centroid_units": "original feature units after winsorization; raw country features are un-clipped",
        },
    }