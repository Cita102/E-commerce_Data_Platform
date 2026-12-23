{{ config(
    materialized='incremental',
    incremental_strategy='merge',
    unique_key='detail_key',
    merge_exclude_columns=['inserted_at'],
    on_schema_change='fail'
) }}
-- Lọc theo thời điểm NẠP, không theo ngày đặt hàng: đơn đến muộn bao lâu cũng không sót.
with new_items as (
    select * from {{ ref('stg_checkout_items') }}
    {% if is_incremental() %}
    where _loaded_at > (select coalesce(max(source_loaded_at), timestamp '1900-01-01') from {{ this }})
    {% endif %}
)

select
    md5(concat_ws('|', i.order_id, i.product_id, i.item_index)) as detail_key,
    coalesce(md5(i.user_id_db), '-1') as customer_key,
    coalesce(p.product_key, '-1') as product_key,
    coalesce(l.location_key, '-1') as location_key,
    coalesce(md5(i.currency_code), '-1') as currency_key,
    cast(strftime(i.event_timestamp, '%Y%m%d') as bigint) as date_key,
    i.order_id,
    i.product_id,          -- giữ lại để vẫn biết sản phẩm nào khi product_key = -1
    i.item_index,
    i.store_id,
    i.event_timestamp,
    coalesce(i.amount, 0) as quantity,
    coalesce(i.amount, 0) >= 50 as is_suspicious_quantity,  -- có 1 đơn 9.999 chiếc; gắn cờ, không xóa
    cast(i.unit_price as decimal(18, 2)) as unit_price_local,
    cast(i.unit_price * i.rate_to_usd as decimal(18, 2)) as unit_price_usd,
    i._loaded_at as source_loaded_at,
    cast(current_timestamp as timestamp) as inserted_at,
    cast(current_timestamp as timestamp) as updated_at
from new_items i
left join {{ ref('dim_product') }} p on p.product_id = i.product_id
left join {{ ref('stg_location') }} l on l.ip_address = i.ip
