CREATE TABLE IF NOT EXISTS raw.event_detail_fetch (
    fetch_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id TEXT NOT NULL REFERENCES raw.event(event_id),
    source_url TEXT NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL,
    content_sha256 CHAR(64) NOT NULL,
    html TEXT NOT NULL,
    bout_count INTEGER NOT NULL CHECK (bout_count > 0)
);

CREATE INDEX IF NOT EXISTS event_detail_fetch_event_idx
    ON raw.event_detail_fetch (event_id, fetched_at DESC);

CREATE TABLE IF NOT EXISTS raw.bout (
    fight_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL REFERENCES raw.event(event_id),
    detail_url TEXT NOT NULL,
    bout_order INTEGER NOT NULL CHECK (bout_order > 0),
    first_seen_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL,
    source_fetch_id BIGINT NOT NULL REFERENCES raw.event_detail_fetch(fetch_id)
);

CREATE INDEX IF NOT EXISTS bout_event_idx ON raw.bout (event_id);
