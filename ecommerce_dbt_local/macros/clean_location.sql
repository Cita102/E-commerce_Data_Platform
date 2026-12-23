{# IP2Location trả lỗi dưới dạng chuỗi dữ liệu -> quy về 'UNK' #}
{% macro clean_location(c) %}
    case when {{ c }} is null or trim({{ c }}) in ('', '-')
              or upper({{ c }}) like '%INVALID%' or upper({{ c }}) like '%MISSING%'
         then 'UNK' else trim({{ c }}) end
{% endmacro %}
