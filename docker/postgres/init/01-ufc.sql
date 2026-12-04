CREATE DATABASE ufc;
\connect ufc

CREATE SCHEMA raw;

CREATE TABLE raw.source_page (
    fetch_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_url TEXT NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL,
    content_sha256 CHAR(64) NOT NULL,
    html TEXT NOT NULL,
    event_count INTEGER NOT NULL CHECK (event_count > 0)
);

CREATE TABLE raw.event (
    event_id TEXT PRIMARY KEY,
    detail_url TEXT NOT NULL,
    event_name TEXT NOT NULL,
    event_date DATE NOT NULL,
    location TEXT NOT NULL,
    first_seen_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL,
    source_fetch_id BIGINT NOT NULL REFERENCES raw.source_page(fetch_id)
);

CREATE INDEX event_date_idx ON raw.event (event_date);
