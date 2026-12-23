-- Bắt fan-out, kể cả do khoảng SCD2 chồng nhau.
select 1 where (select count(*) from {{ ref('fact_sales_order_detail') }})
            != (select count(*) from {{ ref('mart_sales_order_detail') }})
