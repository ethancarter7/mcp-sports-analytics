select
    {{ clean_text('fight_id') }} as fight_id,
    {{ clean_text('event_id') }} as event_id,
    {{ clean_text('detail_url') }} as detail_url,
    bout_order,
    first_seen_at,
    last_seen_at,
    source_fetch_id
from {{ source('ufc', 'bout') }}
