-- {{ config(materialized='table') }}

-- {#-
--   Gold mart 2. Grain: one row per (country_iso3, obs_year) with a real GDP growth observation.

--   Z = (x - mu) / sigma where mu and sigma are the mean and sample standard deviation of growth over
--   the TRAILING {{ var('z_score_window_years') }} calendar years t-{{ var('z_score_window_years') }}..t-1.
--   The current observation is deliberately excluded from its own baseline: otherwise a large shock
--   inflates sigma and masks itself. A Z-Score is only produced when at least
--   {{ var('z_score_min_observations') }} observations exist in the window and sigma > 0.
--   |Z| > {{ var('z_score_threshold') }} is flagged as a macroeconomic shock.
-- -#}

-- with base as (

--     select
--         country_iso3,
--         country_name,
--         region_name,
--         income_level_name,
--         obs_year,
--         gdp_growth_pct
--     from {{ ref('stg_world_bank_indicators') }}
--     where gdp_growth_pct is not null

-- ),

-- rolling as (

--     select
--         *,
--         avg(gdp_growth_pct) over w         as rolling_mean_growth_10y,
--         stddev_samp(gdp_growth_pct) over w as rolling_std_growth_10y,
--         count(gdp_growth_pct) over w       as window_obs_count
--     from base
--     window w as (
--         partition by country_iso3 order by obs_year
--         range between {{ var('z_score_window_years') }} preceding and 1 preceding
--     )

-- ),

-- scored as (

--     select
--         *,
--         case
--             when window_obs_count >= {{ var('z_score_min_observations') }}
--              and rolling_std_growth_10y > 0
--             then (gdp_growth_pct - rolling_mean_growth_10y) / rolling_std_growth_10y
--         end as z_score
--     from rolling

-- )

-- select
--     country_iso3,
--     country_name,
--     region_name,
--     income_level_name,
--     obs_year,
--     gdp_growth_pct,
--     rolling_mean_growth_10y,
--     rolling_std_growth_10y,
--     cast(window_obs_count as integer)                                   as window_obs_count,
--     z_score,
--     abs(z_score)                                                        as abs_z_score,
--     coalesce(abs(z_score) > {{ var('z_score_threshold') }}, false)      as is_macro_shock,
--     case
--         when coalesce(abs(z_score) > {{ var('z_score_threshold') }}, false) and z_score > 0 then 'POSITIVE_SHOCK'
--         when coalesce(abs(z_score) > {{ var('z_score_threshold') }}, false) and z_score < 0 then 'NEGATIVE_SHOCK'
--         else 'NORMAL'
--     end                                                                 as shock_direction
-- from scored
{{ config(materialized='table') }}

{#-
  Gold mart 2. Grain: one row per (country_iso3, obs_year) with a real GDP growth observation.

  Z = (x - mu) / sigma where mu and sigma are the mean and sample standard deviation of growth over
  the TRAILING {{ var('z_score_window_years') }} calendar years t-{{ var('z_score_window_years') }}..t-1.
  The current observation is deliberately excluded from its own baseline: otherwise a large shock
  inflates sigma and masks itself. A Z-Score is only produced when at least
  {{ var('z_score_min_observations') }} observations exist in the window and sigma exceeds a minimum practical threshold.
  |Z| > {{ var('z_score_threshold') }} is flagged as a macroeconomic shock.
-#}

with base as (

    select
        country_iso3,
        country_name,
        region_name,
        income_level_name,
        obs_year,
        gdp_growth_pct
    from {{ ref('stg_world_bank_indicators') }}
    where gdp_growth_pct is not null

),

rolling as (

    select
        *,
        avg(gdp_growth_pct) over w         as rolling_mean_growth_10y,
        stddev_samp(gdp_growth_pct) over w as rolling_std_growth_10y,
        count(gdp_growth_pct) over w       as window_obs_count
    from base
    window w as (
        partition by country_iso3 order by obs_year
        range between {{ var('z_score_window_years') }} preceding and 1 preceding
    )

),

scored as (

    select
        *,
        case
            when window_obs_count >= {{ var('z_score_min_observations') }}
             and rolling_std_growth_10y >= {{ var('z_score_min_stddev_pct', 0.01) }}
            then (gdp_growth_pct - rolling_mean_growth_10y) / nullif(rolling_std_growth_10y, 0)
        end as z_score
    from rolling

)

select
    country_iso3,
    country_name,
    region_name,
    income_level_name,
    obs_year,
    gdp_growth_pct,
    rolling_mean_growth_10y,
    rolling_std_growth_10y,
    cast(window_obs_count as integer)                                   as window_obs_count,
    z_score,
    case
        when window_obs_count < {{ var('z_score_min_observations') }} then 'INSUFFICIENT_HISTORY'
        when rolling_std_growth_10y is null then 'UNDEFINED_VARIANCE'
        when rolling_std_growth_10y < {{ var('z_score_min_stddev_pct', 0.01) }} then 'LOW_VARIANCE'
        else 'VALID'
    end as z_score_quality,
    abs(z_score)                                                        as abs_z_score,
    coalesce(abs(z_score) > {{ var('z_score_threshold') }}, false)      as is_macro_shock,
    
    case
        when z_score is null then 'UNSCORABLE'

        when abs(z_score) > {{ var('z_score_threshold') }}
            and z_score > 0 then 'POSITIVE_SHOCK'

        when abs(z_score) > {{ var('z_score_threshold') }}
            and z_score < 0 then 'NEGATIVE_SHOCK'

        else 'NORMAL'
    end as shock_direction
                                                               
from scored
