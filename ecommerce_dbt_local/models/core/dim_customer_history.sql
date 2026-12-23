-- SCD TYPE 2: mỗi lần email đổi sinh một phiên bản, dựng lại từ lịch sử event.
-- Khoảng hiệu lực nửa mở: [valid_from, valid_to).
with events as (
    select distinct user_id_db, event_id, event_timestamp, sha256(lower(email_address)) as email_hash
    from {{ ref('stg_checkout_items_all') }}
    where user_id_db is not null
),

-- Hai event cùng giây: giữ một, tránh phiên bản có độ dài 0.
one_per_second as (
    select * from events
    qualify row_number() over (partition by user_id_db, event_timestamp order by event_id desc) = 1
),

changes as (
    select
        *,
        lag(email_hash) over (partition by user_id_db order by event_timestamp) as prev_email_hash,
        row_number() over (partition by user_id_db order by event_timestamp) as rn
    from one_per_second
),

versions as (
    select user_id_db, email_hash, event_timestamp as valid_from
    from changes
    where rn = 1 or email_hash is distinct from prev_email_hash
)

select
    md5(user_id_db || '|' || valid_from) as customer_version_key,
    md5(user_id_db) as customer_key,
    user_id_db,
    email_hash,
    valid_from,
    lead(valid_from) over (partition by user_id_db order by valid_from) as valid_to,
    lead(valid_from) over (partition by user_id_db order by valid_from) is null as is_current
from versions
