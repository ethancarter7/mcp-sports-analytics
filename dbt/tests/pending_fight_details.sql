{{ config(severity='warn') }}

select b.fight_id
from {{ ref('stg_ufc__bouts') }} b
join {{ ref('stg_ufc__events') }} e using (event_id)
left join {{ source('ufc', 'bout_detail_fetch') }} d using (fight_id)
left join {{ ref('stg_ufc__bout_detail_unavailable') }} u using (fight_id)
where e.event_date < (now() at time zone 'America/Edmonton')::date
    and d.fight_id is null and u.fight_id is null
