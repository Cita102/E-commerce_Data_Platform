select customer_key from {{ ref('dim_customer_history') }}
group by customer_key having count(*) filter (where is_current) != 1
