{# '1:23.956' -> 83.956 ; '1:30:12.345' -> 5412.345 ; '83.9' -> 83.9 ; anything else -> null #}
{% macro lap_seconds(col) -%}
  case
    when {{ col }} is null then null
    when len(string_split({{ col }}, ':')) = 3 then try_cast(string_split({{ col }}, ':')[1] as double) * 3600
         + try_cast(string_split({{ col }}, ':')[2] as double) * 60 + try_cast(string_split({{ col }}, ':')[3] as double)
    when len(string_split({{ col }}, ':')) = 2 then try_cast(string_split({{ col }}, ':')[1] as double) * 60
         + try_cast(string_split({{ col }}, ':')[2] as double)
    else try_cast({{ col }} as double)
  end
{%- endmacro %}
