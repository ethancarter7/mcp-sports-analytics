select
    {{ clean_text('fight_id') }} as fight_id,
    {{ clean_text('source_url') }} as source_url,
    checked_at,
    content_sha256::text as content_sha256,
    {{ clean_text('reason') }} as reason
from {{ source('ufc', 'bout_detail_unavailable') }}
