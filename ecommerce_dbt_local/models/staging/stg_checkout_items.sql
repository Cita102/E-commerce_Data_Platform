-- Trang cảm ơn bị tải lại sẽ bắn nhiều event cho CÙNG một đơn.
-- Giữ event đầu tiên của đơn, nhưng giữ ĐỦ mọi dòng hàng trong event đó
-- (khách có thể mua cùng product_id với 2 cấu hình khác nhau).
select *
from {{ ref('stg_checkout_items_all') }}
qualify dense_rank() over (
    partition by order_id
    order by event_timestamp, event_id
) = 1
