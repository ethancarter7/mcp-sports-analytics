{% macro clean_text(column) -%}
    case
        when btrim({{ column }}) in ('', '--', '---') then null
        else btrim({{ column }})
    end
{%- endmacro %}
