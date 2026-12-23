with cleaned as (
    select
        trim(ip) as ip_address,
        case when regexp_full_match(upper(trim(country_code)), '[A-Z]{2}')
             then upper(trim(country_code)) else 'UNK' end as country_code,
        {{ clean_location('country_name') }} as country_name,
        {{ clean_location('region_name') }} as region_name,
        {{ clean_location('city_name') }} as city_name
    from {{ source('raw', 'raw_ip_location') }}
    where ip is not null
)
select
    case when country_code = 'UNK' and region_name = 'UNK' and city_name = 'UNK' then '-1'
         else md5(concat_ws('|', country_code, region_name, city_name)) end as location_key,
    *
from cleaned
