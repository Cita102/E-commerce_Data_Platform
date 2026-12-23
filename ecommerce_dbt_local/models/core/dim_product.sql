select md5(cast(product_id as varchar)) as product_key, * from {{ ref('stg_products') }}
union all
select '-1', -1, 'UNKNOWN', null, null, 'Unknown', null
