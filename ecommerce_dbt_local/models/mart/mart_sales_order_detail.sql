select
    f.detail_key, f.order_id, f.event_timestamp, d.full_date, d.month_number,
    f.product_id,
    case when f.product_key = '-1' then 'Not In Catalog' else p.product_name end as product_name,
    p.product_category, p.product_gender,
    l.country_name, l.city_name, c.currency_code,
    f.customer_key,
    h.email_hash as email_hash_at_order_time,   -- SCD2: giá trị TẠI LÚC mua
    cu.email_hash as email_hash_current,        -- SCD1: giá trị hiện tại
    f.quantity, f.is_suspicious_quantity, f.unit_price_usd,
    f.quantity * f.unit_price_usd as revenue_usd
from {{ ref('fact_sales_order_detail') }} f
left join {{ ref('dim_date') }} d using (date_key)
left join {{ ref('dim_product') }} p using (product_key)
left join {{ ref('dim_location') }} l using (location_key)
left join {{ ref('dim_currency') }} c using (currency_key)
left join {{ ref('dim_customer') }} cu on cu.customer_key = f.customer_key
left join {{ ref('dim_customer_history') }} h
    on h.customer_key = f.customer_key
    and f.event_timestamp >= h.valid_from
    and (h.valid_to is null or f.event_timestamp < h.valid_to)
