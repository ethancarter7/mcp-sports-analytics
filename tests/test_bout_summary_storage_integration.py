"""Run against a disposable _test database after all UFC migrations."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest

from ufc_ingest.bouts.parser import parse_bout_links
from ufc_ingest.bouts.summary_parser import parse_bout_summary
from ufc_ingest.bouts.summary_storage import (
    SummaryFetch,
    load_bout_summary,
    pending_summary_fetches,
)


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL not set")
HTML = (Path(__file__).parent / "fixtures" / "bout_summary.html").read_text()


def test_bout_summary_backfill_is_complete_resumable_and_atomic():
    event_id = uuid4().hex
    now = datetime.now(timezone.utc)
    digest = sha256(HTML.encode()).hexdigest()
    links = parse_bout_links(HTML)

    with psycopg.connect(DATABASE_URL) as conn:
        assert conn.info.dbname.endswith("_test"), "Integration tests require a disposable _test database"
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE raw.bout_summary, raw.bout, raw.event_detail_fetch, "
                "raw.event, raw.source_page RESTART IDENTITY CASCADE"
            )
            cur.execute(
                """INSERT INTO raw.source_page
                   (source_url, fetched_at, content_sha256, html, event_count)
                   VALUES ('fixture', %s, %s, %s, 1) RETURNING fetch_id""",
                (now, digest, HTML),
            )
            index_fetch_id = cur.fetchone()[0]
            cur.execute(
                """INSERT INTO raw.event
                   (event_id, detail_url, event_name, event_date, location,
                    first_seen_at, last_seen_at, source_fetch_id)
                   VALUES (%s, %s, 'Fixture', %s, 'Fixture', %s, %s, %s)""",
                (
                    event_id,
                    f"https://ufcstats.com/event-details/{event_id}",
                    (now - timedelta(days=1)).date(),
                    now, now, index_fetch_id,
                ),
            )
            cur.execute(
                """INSERT INTO raw.event_detail_fetch
                   (event_id, source_url, fetched_at, content_sha256, html, bout_count)
                   VALUES (%s, 'fixture', %s, %s, %s, %s) RETURNING fetch_id""",
                (event_id, now, digest, HTML, len(links)),
            )
            fetch_id = cur.fetchone()[0]
            cur.executemany(
                """INSERT INTO raw.bout
                   (fight_id, event_id, detail_url, bout_order,
                    first_seen_at, last_seen_at, source_fetch_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                [
                    (link.fight_id, event_id, link.detail_url, link.bout_order, now, now, fetch_id)
                    for link in links
                ],
            )

    pending = pending_summary_fetches(DATABASE_URL)
    assert [(item.fetch_id, item.event_id) for item in pending] == [(fetch_id, event_id)]
    fetch = SummaryFetch(fetch_id, event_id, HTML)
    parsed = parse_bout_summary(fetch.html)
    first = load_bout_summary(DATABASE_URL, fetch, parsed)
    assert (first.inserted, first.updated, first.complete, first.partial) == (4, 0, 3, 1)
    assert pending_summary_fetches(DATABASE_URL) == []
    assert len(pending_summary_fetches(DATABASE_URL, force=True)) == 1

    second = load_bout_summary(DATABASE_URL, fetch, parsed)
    assert (second.inserted, second.updated) == (0, 4)

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM raw.bout_summary")
            assert cur.fetchone()[0] == 4
            cur.execute(
                "SELECT fighter_1_kd, source_fetch_id FROM raw.bout_summary WHERE fight_id = %s",
                (links[0].fight_id,),
            )
            assert cur.fetchone() == (1, fetch_id)
            cur.execute(
                "SELECT parse_status, parse_issues FROM raw.bout_summary WHERE fight_id = %s",
                (links[3].fight_id,),
            )
            status, issues = cur.fetchone()
            assert status == "partial"
            assert "expected_10_cells_got_0" in issues

    invalid = [replace(parsed[0], fighter_1_kd=99), replace(parsed[1], fighter_2_str=-1), *parsed[2:]]
    with pytest.raises(psycopg.Error):
        load_bout_summary(DATABASE_URL, fetch, invalid)
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT fighter_1_kd FROM raw.bout_summary WHERE fight_id = %s",
                (links[0].fight_id,),
            )
            assert cur.fetchone()[0] == 1
