CREATE TABLE IF NOT EXISTS raw.bout_summary (
    fight_id TEXT PRIMARY KEY REFERENCES raw.bout(fight_id),
    source_fetch_id BIGINT NOT NULL REFERENCES raw.event_detail_fetch(fetch_id),
    fighter_1_id TEXT,
    fighter_1_name TEXT,
    fighter_2_id TEXT,
    fighter_2_name TEXT,
    outcome TEXT CHECK (outcome IN ('win', 'draw', 'no_contest')),
    winner_fighter_id TEXT,
    weight_class TEXT,
    method TEXT,
    method_detail TEXT,
    finish_round INTEGER CHECK (finish_round > 0),
    finish_time_seconds INTEGER CHECK (finish_time_seconds >= 0),
    is_title_fight BOOLEAN,
    fighter_1_kd INTEGER CHECK (fighter_1_kd >= 0),
    fighter_2_kd INTEGER CHECK (fighter_2_kd >= 0),
    fighter_1_str INTEGER CHECK (fighter_1_str >= 0),
    fighter_2_str INTEGER CHECK (fighter_2_str >= 0),
    fighter_1_td INTEGER CHECK (fighter_1_td >= 0),
    fighter_2_td INTEGER CHECK (fighter_2_td >= 0),
    fighter_1_sub INTEGER CHECK (fighter_1_sub >= 0),
    fighter_2_sub INTEGER CHECK (fighter_2_sub >= 0),
    parse_status TEXT NOT NULL CHECK (parse_status IN ('complete', 'partial')),
    parse_issues TEXT[] NOT NULL DEFAULT '{}',
    parsed_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT bout_summary_winner_is_fighter CHECK (
        winner_fighter_id IS NULL
        OR winner_fighter_id IN (fighter_1_id, fighter_2_id)
    )
);

CREATE INDEX IF NOT EXISTS bout_source_fetch_idx ON raw.bout (source_fetch_id);
CREATE INDEX IF NOT EXISTS bout_summary_source_fetch_idx ON raw.bout_summary (source_fetch_id);
