-- Fails if is_macro_shock disagrees with |Z| > threshold, or if a Z-Score exists without a valid baseline.
select country_iso3, obs_year, z_score, is_macro_shock, window_obs_count
from {{ ref('fct_gdp_anomalies') }}
where is_macro_shock <> coalesce(abs(z_score) > {{ var('z_score_threshold') }}, false)
   or (z_score is not null and window_obs_count < {{ var('z_score_min_observations') }})
