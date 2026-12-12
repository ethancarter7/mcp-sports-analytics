select r.fight_id, r.fighter_id, r.round_number
from {{ ref('stg_ufc__fighter_round_stats') }} r
left join {{ ref('stg_ufc__fighter_totals') }} t using (fight_id, fighter_id)
where t.fighter_id is null
