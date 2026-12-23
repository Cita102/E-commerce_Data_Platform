with bounds as (
    select min(order_date) as d0, max(order_date) as d1 from {{ ref('stg_checkout_items') }}
)
select
    cast(strftime(d, '%Y%m%d') as bigint) as date_key,
    cast(d as date) as full_date,
    year(d) as year_number,
    month(d) as month_number,
    dayname(d) as day_name,
    isodow(d) in (6, 7) as is_weekend
from bounds, unnest(generate_series(cast(d0 as timestamp), cast(d1 as timestamp), interval 1 day)) as t(d)
