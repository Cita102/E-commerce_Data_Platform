{% macro parse_price(raw) %}
{#- "1'321.00" (Thụy Sĩ): bỏ dấu nháy. "61٫00" (Ả Rập): đổi thành dấu chấm. -#}
{%- set c = "replace(replace(replace(" ~ raw ~ ", chr(39), ''), chr(8217), ''), chr(1643), '.')" -%}
case
    when {{ c }} is null or trim({{ c }}) = '' then null
    when not regexp_matches({{ c }}, '[.,]') then try_cast({{ c }} as double)
    -- đúng 3 chữ số sau dấu cuối: dấu ngăn nghìn ("1.185")
    when regexp_matches({{ c }}, '[.,]\d{3}$')
        then try_cast(regexp_replace({{ c }}, '[.,]', '', 'g') as double)
    -- dấu cuối cùng là phẩy: định dạng EU ("2.962,00")
    when regexp_matches({{ c }}, ',[^.,]*$')
        then try_cast(replace(replace({{ c }}, '.', ''), ',', '.') as double)
    else try_cast(replace({{ c }}, ',', '') as double)
end
{% endmacro %}
