-- Mọi dòng hàng của mọi event, CHƯA khử trùng.
with events as (
    select
        event_id,
        to_timestamp(time_stamp) at time zone 'UTC' as event_timestamp,
        nullif(trim(ip), '') as ip,
        nullif(trim(store_id), '') as store_id,
        nullif(trim(user_id_db), '') as user_id_db,
        nullif(trim(email_address), '') as email_address,
        try_cast(try_cast(order_id as double) as bigint) as order_id,
        cart_products,
        _loaded_at
    from {{ source('raw', 'raw_checkout') }}
    where time_stamp is not null
),

items as (
    select
        events.* exclude (cart_products),
        i as item_index,
        json_extract(cart_products, '$[' || i || ']') as item
    from events, unnest(range(cast(json_array_length(cart_products) as bigint))) as t(i)
),

parsed as (
    select
        * exclude (item),
        cast(event_timestamp as date) as order_date,
        try_cast(item ->> '$.product_id' as bigint) as product_id,
        try_cast(item ->> '$.amount' as bigint) as amount,
        item ->> '$.price' as price_raw,
        nullif(item ->> '$.currency', '') as currency_symbol
    from items
),

rates as (
    select distinct currency_code, rate_to_usd from {{ ref('seed_currency_rates') }}
),

-- Ký hiệu không đủ để biết tiền tệ: "kr" có thể là SEK/DKK/NOK, và 3 cửa hàng để trống.
-- Vì vậy ưu tiên tiền tệ theo cửa hàng, sau đó mới tới ký hiệu.
with_currency as (
    select p.*, coalesce(sc.currency_code, s.currency_code) as currency_code
    from parsed p
    left join {{ ref('seed_store_currency') }} sc on sc.store_id = p.store_id
    left join {{ ref('seed_currency_rates') }} s on s.currency_symbol = p.currency_symbol
)

select
    p.* exclude (price_raw),
    {{ parse_price('p.price_raw') }} as unit_price,
    r.rate_to_usd
from with_currency p
left join rates r on r.currency_code = p.currency_code
where p.product_id is not null
