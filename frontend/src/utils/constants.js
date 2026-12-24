export const MAX_COMPARE = 6;
export const HEALTH_POLL_MS = 30_000;
export const SERIES_COLORS = ["#06B6D4", "#F59E0B", "#10B981", "#A78BFA", "#F43F5E", "#38BDF8"];
export const CLUSTER_COLORS = ["#06B6D4", "#F59E0B", "#10B981", "#A78BFA", "#F43F5E", "#38BDF8", "#FB923C"];

export const METRICS = [
  { key: "all", label: "All" },
  { key: "gdp", label: "GDP" },
  { key: "yoy", label: "YoY" },
  { key: "cagr", label: "CAGR" },
];

export const RANGES = [
  { label: "10Y", years: 10 },
  { label: "20Y", years: 20 },
  { label: "Max", years: null },
];

/** Default lineage if /health does not report dbt models. Matches dbt_project models. */
export const DEFAULT_LINEAGE = [
  {
    layer: "bronze",
    title: "Bronze · raw extract",
    caption: "Python → DuckDB, World Bank API payloads & country metadata",
    models: ["world_bank_indicators", "world_bank_countries"],
  },
  {
    layer: "silver",
    title: "Silver · cleaned",
    caption: "Pivoted indicators, typed, aggregates excluded (dbt)",
    models: ["stg_world_bank_indicators"],
  },
  {
    layer: "gold",
    title: "Gold · analytics",
    caption: "Rolling CAGR, 5Y volatility, and Z-score shock detection (dbt)",
    models: ["fct_gdp_cagr_volatility", "fct_gdp_anomalies"],
  },
];

/** Reference queries shown in the inspector. Executable directly against DuckDB. */
export const SQL_SNIPPETS = [
  {
    id: "yoy",
    title: "YoY & CPI (Silver)",
    sql: `SELECT country_iso3,
       country_name,
       obs_year,
       gdp_current_usd,
       gdp_growth_pct,
       inflation_cpi_pct
FROM silver.stg_world_bank_indicators
WHERE country_iso3 IN ('USA', 'CHN', 'IND')
ORDER BY country_iso3, obs_year DESC;`,
  },
  {
    id: "cagr",
    title: "Rolling CAGR & Vol",
    sql: `SELECT country_iso3,
       country_name,
       obs_year,
       ROUND(gdp_cagr_5y_pct, 2)         AS cagr_5y_pct,
       ROUND(gdp_cagr_10y_pct, 2)        AS cagr_10y_pct,
       ROUND(growth_volatility_5y_pct, 2) AS volatility_5y_pct
FROM gold.fct_gdp_cagr_volatility
WHERE obs_year = (SELECT MAX(obs_year) FROM gold.fct_gdp_cagr_volatility)
ORDER BY gdp_cagr_5y_pct DESC NULLS LAST;`,
  },
  {
    id: "shocks",
    title: "Macro Shocks (Z-Score)",
    sql: `SELECT country_iso3,
       country_name,
       obs_year,
       ROUND(gdp_growth_pct, 2) AS gdp_growth_pct,
       ROUND(z_score, 2)        AS z_score,
       shock_direction
FROM gold.fct_gdp_anomalies
WHERE is_macro_shock = TRUE
ORDER BY abs_z_score DESC
LIMIT 25;`,
  },
];