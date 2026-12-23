-- Grain: 1 dòng mỗi mã ISO ("$" và "USD $" cùng là USD).
select md5(currency_code) as currency_key, currency_code, min(currency_name) as currency_name
from {{ ref('seed_currency_rates') }}
group by currency_code
union all
select '-1', 'UNK', 'Unknown'
