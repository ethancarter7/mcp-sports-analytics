select
    {{ clean_text('event_id') }} as event_id,
    {{ clean_text('detail_url') }} as detail_url,
    {{ clean_text('event_name') }} as event_name,
    event_date,
    {{ clean_text('location') }} as location,
    first_seen_at,
    last_seen_at,
    source_fetch_id
from {{ source('ufc', 'event') }}
