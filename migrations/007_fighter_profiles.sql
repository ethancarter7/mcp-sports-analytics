CREATE TABLE IF NOT EXISTS raw.fighter_detail_fetch (
    fetch_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fighter_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL,
    content_sha256 CHAR(64) NOT NULL,
    html TEXT NOT NULL,
    UNIQUE (fighter_id, content_sha256),
    UNIQUE (fighter_id, fetch_id)
);

CREATE TABLE IF NOT EXISTS raw.fighter_profile (
    fighter_id TEXT PRIMARY KEY,
    fighter_name TEXT NOT NULL,
    nickname TEXT,
    wins INTEGER NOT NULL CHECK (wins >= 0),
    losses INTEGER NOT NULL CHECK (losses >= 0),
    draws INTEGER NOT NULL CHECK (draws >= 0),
    no_contests INTEGER CHECK (no_contests >= 0),
    height_inches INTEGER CHECK (height_inches > 0),
    weight_lbs NUMERIC CHECK (weight_lbs > 0),
    reach_inches NUMERIC CHECK (reach_inches > 0),
    stance TEXT,
    date_of_birth DATE,
    sig_str_landed_per_min NUMERIC CHECK (sig_str_landed_per_min >= 0),
    sig_str_accuracy_pct NUMERIC CHECK (sig_str_accuracy_pct BETWEEN 0 AND 100),
    sig_str_absorbed_per_min NUMERIC CHECK (sig_str_absorbed_per_min >= 0),
    sig_str_defense_pct NUMERIC CHECK (sig_str_defense_pct BETWEEN 0 AND 100),
    takedown_avg_per_15_min NUMERIC CHECK (takedown_avg_per_15_min >= 0),
    takedown_accuracy_pct NUMERIC CHECK (takedown_accuracy_pct BETWEEN 0 AND 100),
    takedown_defense_pct NUMERIC CHECK (takedown_defense_pct BETWEEN 0 AND 100),
    submission_avg_per_15_min NUMERIC CHECK (submission_avg_per_15_min >= 0),
    source_fetch_id BIGINT NOT NULL,
    parse_status TEXT NOT NULL CHECK (parse_status IN ('complete', 'partial')),
    parse_issues TEXT[] NOT NULL DEFAULT '{}',
    updated_at TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (fighter_id, source_fetch_id)
        REFERENCES raw.fighter_detail_fetch (fighter_id, fetch_id)
);
