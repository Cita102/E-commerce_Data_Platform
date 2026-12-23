-- Incremental phải cho đúng tập dòng như full-refresh: không thừa, không thiếu.
with expected as (
    select md5(concat_ws('|', order_id, product_id, item_index)) as detail_key from {{ ref('stg_checkout_items') }}
)
select detail_key from expected full join {{ ref('fact_sales_order_detail') }} f using (detail_key)
where f.order_id is null or detail_key not in (select detail_key from expected)
