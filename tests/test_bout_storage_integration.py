"""Run with TEST_DATABASE_URL against a disposable UFC database after migrations."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg
import pytest

from ufc_ingest.bouts.parser import parse_bout_links
from ufc_ingest.bouts.storage import EventWork, load_bouts, pending_events


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL not set")
HTML = (Path(__file__).parent / "fixtures" / "event_details.html").read_text()


def test_pending_selection_idempotence_and_rollback():
    event_id = uuid4().hex
    future_id = uuid4().hex
    now = datetime.now(timezone.utc)
    today = datetime.now(ZoneInfo("America/Edmonton")).date()
    event = EventWork(event_id, f"http://ufcstats.com/event-details/{event_id}")
    bouts = []
    for bout in parse_bout_links(HTML):
        fight_id = uuid4().hex
        bouts.append(replace(
            bout, fight_id=fight_id,
            detail_url=f"http://ufcstats.com/fight-details/{fight_id}",
        ))

    with psycopg.connect(DATABASE_URL) as conn:
        assert conn.info.dbname.endswith("_test"), "Integration tests require a disposable _test database"
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE raw.bout, raw.event_detail_fetch, raw.event, raw.source_page "
                "RESTART IDENTITY CASCADE"
            )
            cur.execute(
                """INSERT INTO raw.source_page
                   (source_url, fetched_at, content_sha256, html, event_count)
                   VALUES (%s, %s, %s, %s, 2) RETURNING fetch_id""",
                ("fixture", now, sha256(HTML.encode()).hexdigest(), HTML),
            )
            fetch_id = cur.fetchone()[0]
            cur.executemany(
                """INSERT INTO raw.event
                   (event_id, detail_url, event_name, event_date, location,
                    first_seen_at, last_seen_at, source_fetch_id)
                   VALUES (%s, %s, 'Fixture', %s, 'Fixture', %s, %s, %s)""",
                [
                    (event_id, event.detail_url, today - timedelta(days=1), now, now, fetch_id),
                    (future_id, f"http://ufcstats.com/event-details/{future_id}", today + timedelta(days=1), now, now, fetch_id),
                ],
            )

    pending_ids = {item.event_id for item in pending_events(DATABASE_URL)}
    assert event_id in pending_ids
    assert future_id not in pending_ids

    first = load_bouts(DATABASE_URL, event, HTML, bouts)
    second = load_bouts(DATABASE_URL, event, HTML, bouts)
    assert (first.inserted, first.updated) == (2, 0)
    assert (second.inserted, second.updated) == (0, 2)
    assert event_id not in {item.event_id for item in pending_events(DATABASE_URL)}

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM raw.bout WHERE event_id = %s", (event_id,))
            assert cur.fetchone()[0] == 2
            cur.execute("SELECT count(*) FROM raw.event_detail_fetch WHERE event_id = %s", (event_id,))
            snapshot_count = cur.fetchone()[0]

    bad_bouts = [replace(bouts[0], bout_order=0), bouts[1]]
    with pytest.raises(psycopg.Error):
        load_bouts(DATABASE_URL, event, HTML, bad_bouts)
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM raw.event_detail_fetch WHERE event_id = %s", (event_id,))
            assert cur.fetchone()[0] == snapshot_count
