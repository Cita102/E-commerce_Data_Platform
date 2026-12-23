-- So sánh quy tắc khử trùng cũ (order_id, product_id) với quy tắc mới (event đầu tiên).
with rules as (
    select '1. khong khu trung' as rule, * from {{ ref('stg_checkout_items_all') }}
    union all
    select '2. cu: (order_id, product_id)', * from (
        select * from {{ ref('stg_checkout_items_all') }}
        qualify row_number() over (partition by order_id, product_id order by event_timestamp, event_id, item_index) = 1)
    union all
    select '3. moi: event dau tien cua don', * from {{ ref('stg_checkout_items') }}
)
select rule, count(*) as so_dong, count(distinct order_id) as so_don,
       round(sum(amount * unit_price * rate_to_usd), 2) as doanh_thu_usd,
       round(sum(amount * unit_price * rate_to_usd) filter (where amount < 50), 2) as doanh_thu_bo_sl_bat_thuong
from rules group by rule order by rule
