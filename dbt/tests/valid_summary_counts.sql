select fight_id
from {{ ref('stg_ufc__bout_summary') }}
where finish_time_seconds < 0 or finish_round < 1
    or fighter_1_kd < 0 or fighter_2_kd < 0
    or fighter_1_str < 0 or fighter_2_str < 0
    or fighter_1_td < 0 or fighter_2_td < 0
    or fighter_1_sub < 0 or fighter_2_sub < 0
