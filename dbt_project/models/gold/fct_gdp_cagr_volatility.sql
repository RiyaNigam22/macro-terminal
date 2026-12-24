{{ config(materialized='table') }}

{#-
  Gold mart 1. Grain: one row per (country_iso3, obs_year).

  CAGR_n  = (GDP_t / GDP_{t-n})^(1/n) - 1, on nominal GDP (current US$), reported in %.
  sigma_5 = sample standard deviation of real YoY GDP growth (%) over the 5 calendar years t-4..t.

  All windows are RANGE frames over the integer year, not ROWS frames, so missing years can never
  silently stretch a window. CAGR needs GDP at exactly t-n; volatility needs all 5 observations.
-#}

with base as (

    select
        country_iso3,
        country_name,
        region_name,
        income_level_name,
        obs_year,
        gdp_current_usd,
        gdp_growth_pct
    from {{ ref('stg_world_bank_indicators') }}

),

windowed as (

    select
        *,
        first_value(gdp_current_usd) over (
            partition by country_iso3 order by obs_year
            range between 5 preceding and 5 preceding
        ) as gdp_5y_ago,
        first_value(gdp_current_usd) over (
            partition by country_iso3 order by obs_year
            range between 10 preceding and 10 preceding
        ) as gdp_10y_ago,
        stddev_samp(gdp_growth_pct) over (
            partition by country_iso3 order by obs_year
            range between 4 preceding and current row
        ) as growth_sigma_raw,
        count(gdp_growth_pct) over (
            partition by country_iso3 order by obs_year
            range between 4 preceding and current row
        ) as growth_obs_5y
    from base

)

select
    country_iso3,
    country_name,
    region_name,
    income_level_name,
    obs_year,
    gdp_current_usd,
    gdp_growth_pct,
    gdp_5y_ago,
    gdp_10y_ago,
    case
        when gdp_current_usd > 0 and gdp_5y_ago > 0
        then (power(cast(gdp_current_usd as double) / cast(gdp_5y_ago as double), 1.0 / 5) - 1) * 100
    end                                                              as gdp_cagr_5y_pct,
    case
        when gdp_current_usd > 0 and gdp_10y_ago > 0
        then (power(cast(gdp_current_usd as double) / cast(gdp_10y_ago as double), 1.0 / 10) - 1) * 100
    end                                                              as gdp_cagr_10y_pct,
    case when growth_obs_5y = 5 then growth_sigma_raw end            as growth_volatility_5y_pct,
    cast(growth_obs_5y as integer)                                   as growth_obs_5y
from windowed
