-- Fails (returns rows) if any World Bank aggregate leaked into the silver layer.
select country_iso3, country_name, region_name
from {{ ref('stg_world_bank_indicators') }}
where region_name = 'Aggregates'
   or length(country_iso3) <> 3
   or country_iso3 in (
        'WLD','EUU','OED','HIC','LIC','LMC','MIC','UMC','LMY','ARB','EAS','EAP','ECS','ECA',
        'LCN','LAC','MEA','MNA','SAS','SSF','SSA','NAC','CEB','CSS','EMU','FCS','HPC','IBD',
        'IBT','IDA','IDB','IDX','LDC','LTE','OSS','PRE','PSS','PST','SST','TEA','TEC','TLA',
        'TMN','TSA','TSS','AFE','AFW','INX'
   )
