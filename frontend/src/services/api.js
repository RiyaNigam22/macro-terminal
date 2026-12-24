/**
 * Macro Terminal — FastAPI service bridge
 *
 * Frontend: React + Vite
 * Backend: FastAPI
 *
 * Handles:
 * - Countries
 * - Country comparison
 * - Monte Carlo simulation
 * - Clustering
 * - Anomaly detection
 * - Pipeline health
 */

import axios from "axios";

export const API_BASE = (
  import.meta.env.VITE_API_BASE_URL ||
  "http://localhost:8000/api/v1"
).replace(/\/$/, "");

/* ---------------- API ERRORS ---------------- */

export class ApiError extends Error {
  constructor(message, { status = null, detail = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

const client = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
  headers: {
    Accept: "application/json",
    "Content-Type": "application/json",
  },
});

function toApiError(error) {
  if (error.response) {
    const { status, data } = error.response;

    let detail = data?.detail ?? data?.message ?? null;

    if (Array.isArray(detail)) {
      detail = detail
        .map((item) => {
          const location = item.loc?.slice(1).join(".");
          return [location, item.msg]
            .filter(Boolean)
            .join(": ");
        })
        .join("; ");
    } else if (detail && typeof detail === "object") {
      detail = JSON.stringify(detail);
    }

    return new ApiError(
      detail || `API request failed: ${status}`,
      { status, detail }
    );
  }

  if (error.code === "ECONNABORTED") {
    return new ApiError(
      "The API request timed out. Please try again."
    );
  }

  return new ApiError(
    `Cannot reach FastAPI at ${API_BASE}. Check that the backend is running on port 8000.`
  );
}

client.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isCancel(error)) {
      throw error;
    }

    throw toApiError(error);
  }
);

/* ---------------- HELPERS ---------------- */

const pick = (object, ...keys) => {
  for (const key of keys) {
    if (
      object &&
      object[key] !== undefined &&
      object[key] !== null
    ) {
      return object[key];
    }
  }

  return undefined;
};

const num = (value) => {
  if (value === null || value === undefined || value === "") {
    return null;
  }

  const converted = Number(value);

  return Number.isFinite(converted)
    ? converted
    : null;
};

const asList = (data, ...keys) => {
  if (Array.isArray(data)) {
    return data;
  }

  for (const key of [
    ...keys,
    "data",
    "items",
    "results",
  ]) {
    if (Array.isArray(data?.[key])) {
      return data[key];
    }
  }

  return [];
};

/* ---------------- COUNTRIES ---------------- */

function normalizeCountry(country) {
  if (typeof country === "string") {
    return {
      code: country,
      name: country,
      region: null,
    };
  }

  const code = pick(
    country,
    "country_code",
    "iso3",
    "iso_code",
    "code",
    "id"
  );

  if (!code) {
    return null;
  }

  return {
    code: String(code),

    name: String(
      pick(
        country,
        "country_name",
        "name",
        "country"
      ) ?? code
    ),

    region: pick(
      country,
      "region",
      "region_name"
    ) ?? null,
  };
}

export async function getCountries({ signal } = {}) {
  const { data } = await client.get("/countries", {
    signal,
  });

  return asList(data, "countries")
    .map(normalizeCountry)
    .filter(Boolean)
    .sort((a, b) => a.name.localeCompare(b.name));
}

/* ---------------- COUNTRY COMPARISON ---------------- */


function normalizeComparisonRow(row, fallbackCode) {
  const code =
    pick(row, "country_code", "iso3", "code", "country") ??
    fallbackCode;

  const year = num(pick(row, "year", "date", "period"));

  if (!code || year === null) {
    return null;
  }

  return {
    code: String(code),
    year,

    gdp: num(
      pick(
        row,
        "gdp_current_usd",
        "gdp_usd",
        "gdp",
        "gdp_value"
      )
    ),

    yoy: num(
      pick(
        row,
        "gdp_growth_pct",
        "yoy_growth_pct",
        "yoy_growth",
        "growth_pct"
      )
    ),

    cagr: num(
      pick(
        row,
        "gdp_cagr_5y_pct",
        "cagr_5y_pct",
        "cagr_5y",
        "rolling_cagr_5y"
      )
    ),

    cagr10y: num(
      pick(
        row,
        "gdp_cagr_10y_pct",
        "cagr_10y_pct"
      )
    ),

    volatility: num(
      pick(
        row,
        "growth_volatility_5y_pct",
        "volatility_5y_pct"
      )
    ),

    inflation: num(
      pick(row, "inflation_cpi_pct")
    ),

    trade: num(
      pick(row, "trade_pct_gdp")
    ),
  };
}



export async function getComparison(
  codes,
  { startYear, endYear, signal } = {}
) {
  if (!codes?.length) {
    return [];
  }

  const params = new URLSearchParams();

  codes.forEach((code) => {
    params.set("country_codes", codes.join(","));
  });

  if (startYear != null) {
    params.set("start_year", String(startYear));
  }

  if (endYear != null) {
    params.set("end_year", String(endYear));
  }

  const { data } = await client.get(
    "/countries/comparison",
    {
      params,
      signal,
    }
  );

  let rows = [];

  // Actual FastAPI response:
  // { countries: [{ country_code, series: [...] }] }

  if (Array.isArray(data?.countries)) {
    rows = data.countries.flatMap((country) => {
      const code = country.country_code;

      return (country.series ?? []).map((row) =>
        normalizeComparisonRow(row, code)
      );
    });
  } else if (data?.countries && typeof data.countries === "object") {
    rows = Object.entries(data.countries).flatMap(([code, country]) =>
      (country?.series ?? []).map((row) => normalizeComparisonRow(row, code))
    );
  } else if (Array.isArray(data?.series)) {
    rows = data.series.map((row) =>
      normalizeComparisonRow(row)
    );
  } else {
    rows = asList(
      data,
      "rows",
      "comparison"
    ).map((row) => normalizeComparisonRow(row));
  }

  return rows
    .filter(Boolean)
    .sort((a, b) => a.year - b.year);
}

/* ---------------- MONTE CARLO ---------------- */

export async function runMonteCarlo(
  {
    countryCode,
    horizonYears,
    tariffShockPct = 0,
    interestRateAdjPct = 0,
    numSimulations = 5000,
  },
  { signal } = {}
) {
  /*
   * Send the fields accepted by the backend.
   *
   * The two scenario controls are intentionally
   * excluded until their supported backend
   * schema names and calculations are verified.
   */

  const body = {
    country_code: countryCode,
    horizon_years: horizonYears,
    num_simulations: numSimulations,
    tariff_impact_pct: tariffShockPct,
    interest_rate_shock_pct: interestRateAdjPct,
  };

  const { data } = await client.post(
    "/simulation/monte-carlo",
    body,
    {
      signal,
      timeout: 60000,
    }
  );

  return normalizeSimulation(data);
}

function normalizeSimulation(data) {
  const readPercentile = (row, percentile) =>
    num(
      pick(
        row,
        `p${percentile}`,
        `percentile_${percentile}`,
        `p_${percentile}`,
        `P${percentile}`,
        String(percentile)
      )
    );

  let rows = [];

  const projections = pick(
    data,
    "projections",
    "forecast",
    "fan",
    "bands",
    "data"
  );

  if (Array.isArray(projections)) {
    rows = projections.map((row) => ({
      year: num(pick(row, "year", "t")),
      p10: readPercentile(row, 10),
      p50: readPercentile(row, 50),
      p80: readPercentile(row, 80),
      p95: readPercentile(row, 95),
      baseline: num(
        pick(
          row,
          "baseline_median_gdp_usd",
          "baseline_p50",
          "baseline_median",
          "baseline"
        )
      ),
    }));
  } else {
    const percentiles = pick(
      data,
      "percentiles",
      "quantiles",
      "gdp_projection_usd"
    );

    const years = pick(
      data,
      "years",
      "horizon",
      "timeline"
    );

    if (percentiles && Array.isArray(years)) {
      const at = (percentile, index) => {
        const values =
          percentiles[`p${percentile}`] ??
          percentiles[`percentile_${percentile}`] ??
          percentiles[String(percentile)];

        return num(values?.[index]);
      };

      const baselineSeries = Array.isArray(data?.baseline_median_gdp_usd)
        ? data.baseline_median_gdp_usd
        : [];

      rows = years.map((year, index) => ({
        year: num(year),
        p10: at(10, index),
        p50: at(50, index),
        p80: at(80, index),
        p95: at(95, index),
        baseline: num(baselineSeries[index]),
      }));
    }
  }

  rows = rows.filter(
    (row) =>
      row.year !== null &&
      [
        row.p10,
        row.p50,
        row.p80,
        row.p95,
      ].every((value) => value !== null)
  );

  if (!rows.length) {
    throw new ApiError(
      "Simulation returned no usable percentile bands (p10, p50, p80, p95)."
    );
  }

  rows.sort((a, b) => a.year - b.year);

  return {
    rows,

    baseline: num(
      pick(
        data,
        "baseline_gdp",
        "base_gdp",
        "last_gdp",
        "starting_gdp"
      )
    ),

    simulations: num(
      pick(
        data,
        "num_simulations",
        "n_simulations",
        "simulations"
      )
    ),

    summary: data?.summary ?? null,
  };
}


/* ---------------- CLUSTERING ---------------- */

function normalizeClusterCountry(country) {
  if (!country || typeof country !== "object") {
    return null;
  }

  const code = pick(
    country,
    "country_code",
    "iso3",
    "code"
  );

  if (!code) return null;

  return {
    code: String(code),

    name: String(
      pick(country, "country_name", "name") ?? code
    ),

    region: pick(country, "region") ?? null,

    clusterId: String(
      pick(country, "cluster_id", "cluster") ?? "0"
    ),

    growth: num(
      pick(
        country,
        "avg_growth_10y_pct",
        "avg_growth_10y",
        "avg_growth"
      )
    ),

    volatility: num(
      pick(
        country,
        "growth_volatility_pct",
        "volatility",
        "growth_std"
      )
    ),

    inflation: num(
      pick(country, "avg_inflation_pct")
    ),

    gdp: num(
      pick(
        country,
        "gdp_current_usd",
        "gdp_usd",
        "latest_gdp",
        "gdp"
      )
    ),

    cagr: num(
      pick(
        country,
        "gdp_cagr_5y_pct",
        "cagr_5y_pct",
        "cagr_5y"
      )
    ),
  };
}

export async function getClustering({ signal } = {}) {
  const { data } = await client.get(
    "/analytics/clustering",
    { signal }
  );

  // Backend returns:
  // {
  //   countries: [...],
  //   centroids: [...],
  //   metrics: {...}
  // }

  if (!Array.isArray(data?.countries) || !Array.isArray(data?.centroids)) {
    throw new ApiError("Clustering response must contain countries and centroids arrays.");
  }

  const countries = asList(data, "countries")
    .map(normalizeClusterCountry)
    .filter(Boolean);

  const groups = new Map();

  // Initialize clusters using backend centroids.
  for (const centroid of asList(data, "centroids")) {
    const id = String(centroid.cluster_id);

    groups.set(id, {
      id,

      label: centroid.label ?? `Cluster ${id}`,

      description: centroid.description ?? null,

      centroid: {
        growth: num(centroid.avg_growth_10y_pct),
        volatility: num(centroid.growth_volatility_pct),
        inflation: num(centroid.avg_inflation_pct),
      },

      countries: [],
    });
  }

  // Assign countries to their clusters.
  for (const country of countries) {
    const id = country.clusterId;

    if (!groups.has(id)) {
      groups.set(id, {
        id,
        label: `Cluster ${id}`,
        description: null,
        centroid: null,
        countries: [],
      });
    }

    groups.get(id).countries.push(country);
  }

  const clusters = [...groups.values()].sort(
    (a, b) =>
      a.id.localeCompare(b.id, undefined, {
        numeric: true,
      })
  );

  return {
    clusters,
    countries,

    metrics: data?.metrics ?? null,

    asOfYear: data?.as_of_year ?? null,

    totalCountries: data?.n_countries ?? countries.length,
  };
}

/* ---------------- ANOMALIES ---------------- */

export async function getAnomalies({ signal } = {}) {
  const { data } = await client.get(
    "/analytics/anomalies",
    {
      params: { limit: 5000 },
      signal,
    }
  );

  const items = asList(
    data,
    "shocks",
    "anomalies"
  )
      
    .map((anomaly) => ({
      code: String(
        pick(anomaly, "country_code", "country_iso3", "iso3", "code", "country") ?? "—"
      ),
      name: pick(anomaly, "country_name", "name") ?? null,
      year: num(pick(anomaly, "year", "obs_year")),
      metric: String(pick(anomaly, "metric", "indicator") ?? "GDP growth"),
      z: num(pick(anomaly, "z_score", "zscore", "z")),
      value: num(pick(anomaly, "value", "yoy_growth_pct", "gdp_growth_pct")),
      direction: pick(anomaly, "shock_direction", "direction") ?? null,
      quality: pick(anomaly, "z_score_quality") ?? null,
      contextLabel: pick(anomaly, "context_label") ?? null,
      context: Array.isArray(anomaly.context) ? anomaly.context : [],
      historicalMean: num(pick(anomaly, "rolling_mean_growth_10y")),
      historicalStddev: num(pick(anomaly, "rolling_std_growth_10y")),
    }))

    .sort(
      (a, b) =>
        Math.abs(b.z ?? 0) -
        Math.abs(a.z ?? 0)
    );

  const reported = num(
    pick(
      data,
      "total_matches",
      "count",
      "total",
      "anomaly_count"
    )
  );

  return {
    count: reported ?? items.length,
    items,
  };
}

/* ---------------- PIPELINE HEALTH ---------------- */

export async function getHealth({ signal } = {}) {
  const { data } = await client.get(
    "/health",
    {
      signal,
      timeout: 10000,
    }
  );

  const statusRaw = String(
    pick(data, "status", "state") ?? "unknown"
  ).toLowerCase();

  const status = [
    "ok",
    "healthy",
    "up",
    "ready",
  ].includes(statusRaw)
    ? "healthy"
    : [
        "degraded",
        "warning",
        "stale",
      ].includes(statusRaw)
      ? "degraded"
      : statusRaw === "unknown"
        ? "unknown"
        : "down";

  const dbt =
    pick(data, "dbt", "pipeline") ?? {};

  const rawTests =
    pick(dbt, "tests", "test_results") ??
    pick(data, "dbt_tests", "tests");

  let tests = [];
  let summary = null;

  if (Array.isArray(rawTests)) {
    tests = rawTests.map((test) => ({
      name: String(
        pick(
          test,
          "name",
          "test",
          "unique_id"
        ) ?? "unnamed_test"
      ),

      status: String(
        pick(
          test,
          "status",
          "result"
        ) ?? "unknown"
      ).toLowerCase(),

      model: pick(
        test,
        "model",
        "table"
      ) ?? null,
    }));
  } else if (
    rawTests &&
    typeof rawTests === "object"
  ) {
    summary = {
      passed:
        num(
          pick(rawTests, "passed", "pass")
        ) ?? 0,

      failed:
        num(
          pick(rawTests, "failed", "fail")
        ) ?? 0,
    };
  }

  if (!summary && tests.length) {
    const passed = tests.filter(
      (test) =>
        [
          "pass",
          "passed",
          "success",
          "ok",
        ].includes(test.status)
    ).length;

    summary = {
      passed,
      failed: tests.length - passed,
    };
  }

  const models = asList(
    pick(dbt, "models") ??
    pick(data, "models"),
    "models"
  ).map((model) => ({
    name: String(
      pick(
        model,
        "name",
        "model"
      ) ?? "model"
    ),

    layer: String(
      pick(
        model,
        "layer",
        "schema"
      ) ?? ""
    ).toLowerCase(),

    rows: num(
      pick(
        model,
        "rows",
        "row_count"
      )
    ),
  }));

  return {
    status,

    countriesLoaded: num(
      pick(
        data,
        "countries_loaded",
        "country_count",
        "countries"
      )
    ),

    lastUpdated:
      pick(
        data,
        "last_updated",
        "data_freshness",
        "last_refresh",
        "last_etl_run",
        "freshness"
      ) ?? null,

    version:
      pick(
        data,
        "version",
        "api_version"
      ) ?? null,

    database:
      pick(
        data,
        "database",
        "db_path",
        "duckdb_path"
      ) ?? null,

    tests,

    testSummary: summary,

    models,
  };
}
