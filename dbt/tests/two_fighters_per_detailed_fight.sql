with detailed_fights as (
    select distinct fight_id from {{ source('ufc', 'bout_detail_fetch') }}
)
select d.fight_id
from detailed_fights d
left join {{ ref('stg_ufc__fighter_totals') }} t using (fight_id)
group by d.fight_id
having count(t.fighter_id) <> 2 or count(distinct t.fighter_id) <> 2
