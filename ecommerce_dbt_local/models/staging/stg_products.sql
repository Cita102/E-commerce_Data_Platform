select
    cast(product_id as bigint) as product_id,
    nullif(trim(name), '') as product_name,
    nullif(trim(sku), '') as product_sku,
    nullif(trim(category_name), '') as product_category,
    case
        when lower(trim(gender)) in (
            'women', 'female', 'femelle', 'femeie', 'kadın', 'mujer', 'női',
            'frauen', 'sieviete', 'vrouw', 'женски', 'donna', 'kvinne',
            'naine', 'nainen', 'žena', 'ženski'
        ) then 'Female'
        when lower(trim(gender)) = 'men' then 'Male'
        when lower(trim(gender)) in ('kids', 'çocuk') then 'Kids'
        else 'Unknown'
    end as product_gender,
    try_cast(price as decimal(18, 2)) as product_base_price
from {{ source('raw', 'raw_products') }}
where product_id is not null
