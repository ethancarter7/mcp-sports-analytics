CREATE TABLE IF NOT EXISTS raw.bout_detail_unavailable (
    fight_id TEXT PRIMARY KEY REFERENCES raw.bout(fight_id),
    source_url TEXT NOT NULL,
    checked_at TIMESTAMPTZ NOT NULL,
    content_sha256 CHAR(64) NOT NULL,
    html TEXT NOT NULL,
    reason TEXT NOT NULL CHECK (reason = 'round_stats_unavailable')
);
