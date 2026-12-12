select fighter_id
from {{ ref('stg_ufc__fighter_profiles') }}
where wins < 0 or losses < 0 or draws < 0 or no_contests < 0
    or sig_str_landed_per_min < 0 or sig_str_absorbed_per_min < 0
    or takedown_avg_per_15_min < 0 or submission_avg_per_15_min < 0
    or sig_str_accuracy_pct not between 0 and 100
    or sig_str_defense_pct not between 0 and 100
    or takedown_accuracy_pct not between 0 and 100
    or takedown_defense_pct not between 0 and 100
