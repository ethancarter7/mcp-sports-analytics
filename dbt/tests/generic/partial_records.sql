{% test partial_records(model) %}
{{ config(severity='warn') }}
select * from {{ model }} where parse_status = 'partial'
{% endtest %}
