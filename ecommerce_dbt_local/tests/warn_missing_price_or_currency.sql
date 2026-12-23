-- Giá không đọc được hoặc không rõ tiền tệ sẽ âm thầm làm sai doanh thu -> phải thấy được.
{{ config(severity='warn') }}
select detail_key, order_id, store_id from {{ ref('fact_sales_order_detail') }}
where unit_price_local is null or currency_key = '-1'
