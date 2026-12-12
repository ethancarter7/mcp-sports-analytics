{% test row_count_matches(model, raw_table) %}
-- A single statement gives both counts the same snapshot while ingestion runs.
with counts as (
    select
        (select count(*) from {{ model }}) as staged_rows,
        (select count(*) from {{ source('ufc', raw_table) }}) as raw_rows
)
select * from counts where staged_rows <> raw_rows
{% endtest %}
