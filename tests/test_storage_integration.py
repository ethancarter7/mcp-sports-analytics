"""Run with TEST_DATABASE_URL against a disposable UFC database."""

import os
from dataclasses import replace
from pathlib import Path

import psycopg
import pytest

from ufc_ingest.events.parser import parse_events
from ufc_ingest.events.storage import load_events


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL not set")
HTML = (Path(__file__).parent / "fixtures" / "events.html").read_text()


def test_repeat_load_is_idempotent_and_parse_failure_writes_nothing():
    events = parse_events(HTML)
    with psycopg.connect(DATABASE_URL) as conn:
        assert conn.info.dbname.endswith("_test"), "Integration tests require a disposable _test database"
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE raw.bout, raw.event_detail_fetch, raw.event, raw.source_page "
                "RESTART IDENTITY CASCADE"
            )

    first = load_events(DATABASE_URL, "http://ufcstats.com/statistics/events/completed?page=all", HTML, events)
    second = load_events(DATABASE_URL, "http://ufcstats.com/statistics/events/completed?page=all", HTML, events)
    assert (first.inserted, first.updated) == (2, 0)
    assert (second.inserted, second.updated) == (0, 2)

    with pytest.raises(ValueError, match="fewer events"):
        load_events(DATABASE_URL, "test", HTML, events[:1])

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM raw.event WHERE event_id IN ('abc123', 'def456')")
            assert cur.fetchone()[0] == 2
            cur.execute("SELECT count(*) FROM raw.source_page")
            page_count = cur.fetchone()[0]

    bad_events = [replace(events[0], event_date="not-a-date"), events[1]]
    with pytest.raises(psycopg.Error):
        load_events(DATABASE_URL, "test", HTML, bad_events)
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM raw.source_page")
            assert cur.fetchone()[0] == page_count
            cur.execute("SELECT event_date FROM raw.event WHERE event_id = 'abc123'")
            assert cur.fetchone()[0] == events[0].event_date

    with pytest.raises(ValueError, match="empty event index"):
        load_events(DATABASE_URL, "test", "", [])
