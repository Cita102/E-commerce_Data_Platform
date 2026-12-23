-- SCD TYPE 1: 1 dòng mỗi khách, chỉ giữ giá trị MỚI NHẤT.
select
    md5(user_id_db) as customer_key,
    user_id_db,
    sha256(lower(email_address)) as email_hash
from {{ ref('stg_checkout_items_all') }}
where user_id_db is not null
qualify row_number() over (partition by user_id_db order by event_timestamp desc, event_id desc) = 1
union all
select '-1', 'UNKNOWN', null
