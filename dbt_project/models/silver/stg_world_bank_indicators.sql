{{ config(materialized='table') }}

{#-
  Silver layer. Grain: one row per (country_iso3, obs_year).

  * Pivots the four long-format bronze indicators into typed columns.
  * Drops null observations, malformed ISO-3 codes and non-integer years.
  * Excludes every World Bank aggregate (World, Sub-Saharan Africa, income groups, ...) by
    inner-joining the country reference list and rejecting region = 'Aggregates'.
  * Enforces datatypes (see the contract in schema.yml).
-#}

with indicators as (

    select
        upper(trim(country_iso3_code))   as country_iso3,
        try_cast(obs_year as integer)    as obs_year,
        indicator_id,
        value,
        ingested_at
    from {{ source('bronze_raw', 'world_bank_indicators') }}
    where value is not null
      and isfinite(value)
      and country_iso3_code is not null
      and regexp_matches(upper(trim(country_iso3_code)), '^[A-Z]{3}$')
      and try_cast(obs_year as integer) is not null

),

countries as (

    select
        upper(trim(country_iso3_code))   as country_iso3,
        upper(trim(iso2_code))           as country_iso2,
        trim(country_name)               as country_name,
        trim(region_name)                as region_name,
        trim(income_level_name)          as income_level_name
    from {{ source('bronze_raw', 'world_bank_countries') }}
    where region_name is not null
      and trim(region_name) <> 'Aggregates'

),

pivoted as (

    select
        country_iso3,
        obs_year,
        max(case when indicator_id = 'NY.GDP.MKTP.CD'    then value end) as gdp_current_usd,
        max(case when indicator_id = 'NY.GDP.MKTP.KD.ZG' then value end) as gdp_growth_pct,
        max(case when indicator_id = 'FP.CPI.TOTL.ZG'    then value end) as inflation_cpi_pct,
        max(case when indicator_id = 'NE.TRD.GNFS.ZS'    then value end) as trade_pct_gdp,
        max(ingested_at)                                                  as latest_ingested_at
    from indicators
    group by country_iso3, obs_year

)

select
    cast(p.country_iso3 as varchar)            as country_iso3,
    cast(c.country_iso2 as varchar)            as country_iso2,
    cast(c.country_name as varchar)            as country_name,
    cast(c.region_name as varchar)             as region_name,
    cast(c.income_level_name as varchar)       as income_level_name,
    cast(p.obs_year as integer)                as obs_year,
    cast(p.gdp_current_usd as decimal(24, 2))  as gdp_current_usd,
    cast(p.gdp_growth_pct as double)           as gdp_growth_pct,
    cast(p.inflation_cpi_pct as double)        as inflation_cpi_pct,
    cast(p.trade_pct_gdp as double)            as trade_pct_gdp,
    cast(p.latest_ingested_at as timestamp)    as latest_ingested_at
from pivoted p
inner join countries c using (country_iso3)
where p.gdp_current_usd   is not null
   or p.gdp_growth_pct    is not null
   or p.inflation_cpi_pct is not null
   or p.trade_pct_gdp     is not null
