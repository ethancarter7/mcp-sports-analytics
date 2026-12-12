{{ config(severity='warn') }}

with fighters as (
    select fighter_1_id as fighter_id from {{ ref('stg_ufc__bout_summary') }}
    union
    select fighter_2_id from {{ ref('stg_ufc__bout_summary') }}
    union
    select fighter_id from {{ ref('stg_ufc__fighter_totals') }}
)
select f.fighter_id
from fighters f
left join {{ ref('stg_ufc__fighter_profiles') }} p using (fighter_id)
where f.fighter_id is not null and p.fighter_id is null
