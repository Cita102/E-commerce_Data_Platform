select location_key, country_code, min(country_name) as country_name, region_name, city_name
from {{ ref('stg_location') }}
where location_key != '-1'
group by all
union all
select '-1', 'UNK', 'Unknown', 'UNK', 'UNK'
