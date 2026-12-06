CREATE TABLE IF NOT EXISTS raw.bout_detail_fetch (
    fetch_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fight_id TEXT NOT NULL REFERENCES raw.bout(fight_id),
    source_url TEXT NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL,
    content_sha256 CHAR(64) NOT NULL,
    html TEXT NOT NULL,
    round_count INTEGER NOT NULL CHECK (round_count > 0),
    UNIQUE (fight_id, content_sha256)
);

CREATE INDEX IF NOT EXISTS bout_detail_fetch_fight_idx
    ON raw.bout_detail_fetch (fight_id, fetched_at DESC);

CREATE TABLE IF NOT EXISTS raw.bout_fighter_totals (
    fight_id TEXT NOT NULL REFERENCES raw.bout(fight_id),
    fighter_id TEXT NOT NULL,
    fighter_name TEXT NOT NULL,
    fighter_order SMALLINT NOT NULL CHECK (fighter_order IN (1, 2)),
    source_fetch_id BIGINT NOT NULL REFERENCES raw.bout_detail_fetch(fetch_id),
    knockdowns INTEGER,
    sig_str_landed INTEGER,
    sig_str_attempted INTEGER,
    total_str_landed INTEGER,
    total_str_attempted INTEGER,
    takedowns_landed INTEGER,
    takedowns_attempted INTEGER,
    submission_attempts INTEGER,
    reversals INTEGER,
    control_seconds INTEGER,
    head_landed INTEGER,
    head_attempted INTEGER,
    body_landed INTEGER,
    body_attempted INTEGER,
    leg_landed INTEGER,
    leg_attempted INTEGER,
    distance_landed INTEGER,
    distance_attempted INTEGER,
    clinch_landed INTEGER,
    clinch_attempted INTEGER,
    ground_landed INTEGER,
    ground_attempted INTEGER,
    PRIMARY KEY (fight_id, fighter_id),
    UNIQUE (fight_id, fighter_order)
);

CREATE TABLE IF NOT EXISTS raw.bout_fighter_round_stats (
    fight_id TEXT NOT NULL,
    fighter_id TEXT NOT NULL,
    round_number INTEGER NOT NULL CHECK (round_number > 0),
    source_fetch_id BIGINT NOT NULL REFERENCES raw.bout_detail_fetch(fetch_id),
    knockdowns INTEGER,
    sig_str_landed INTEGER,
    sig_str_attempted INTEGER,
    total_str_landed INTEGER,
    total_str_attempted INTEGER,
    takedowns_landed INTEGER,
    takedowns_attempted INTEGER,
    submission_attempts INTEGER,
    reversals INTEGER,
    control_seconds INTEGER,
    head_landed INTEGER,
    head_attempted INTEGER,
    body_landed INTEGER,
    body_attempted INTEGER,
    leg_landed INTEGER,
    leg_attempted INTEGER,
    distance_landed INTEGER,
    distance_attempted INTEGER,
    clinch_landed INTEGER,
    clinch_attempted INTEGER,
    ground_landed INTEGER,
    ground_attempted INTEGER,
    PRIMARY KEY (fight_id, fighter_id, round_number),
    FOREIGN KEY (fight_id, fighter_id)
        REFERENCES raw.bout_fighter_totals(fight_id, fighter_id)
);

CREATE INDEX IF NOT EXISTS bout_fighter_round_stats_fighter_idx
    ON raw.bout_fighter_round_stats (fighter_id, round_number);
