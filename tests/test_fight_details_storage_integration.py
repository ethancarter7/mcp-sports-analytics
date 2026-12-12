"""Run against a disposable _test database after all UFC migrations."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg
import pytest

from ufc_ingest.bouts.details_parser import parse_fight_details
from ufc_ingest.bouts.details_storage import (
    BoutWork, load_fight_details, pending_bout_details,
    record_unavailable_fight_details,
)


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL not set")
HTML = (Path(__file__).parent / "fixtures" / "fight_details.html").read_text()
UNAVAILABLE_HTML = (Path(__file__).parent / "fixtures" / "fight_stats_unavailable.html").read_text()


def test_detail_load_is_resumable_deduplicated_and_atomic():
    event_id = uuid4().hex
    fight_id = uuid4().hex
    now = datetime.now(timezone.utc)
    digest = sha256(HTML.encode()).hexdigest()
    work = BoutWork(fight_id, f"https://ufcstats.com/fight-details/{fight_id}")

    with psycopg.connect(DATABASE_URL) as conn:
        assert conn.info.dbname.endswith("_test"), "Integration tests require a disposable _test database"
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE raw.bout_fighter_round_stats, raw.bout_fighter_totals, "
                "raw.bout_detail_fetch, raw.bout_detail_unavailable, raw.bout_summary, "
                "raw.bout, raw.event_detail_fetch, "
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
                    event_id, f"https://ufcstats.com/event-details/{event_id}",
                    datetime.now(ZoneInfo("America/Edmonton")).date() - timedelta(days=1),
                    now, now, index_fetch_id,
                ),
            )
            cur.execute(
                """INSERT INTO raw.event_detail_fetch
                   (event_id, source_url, fetched_at, content_sha256, html, bout_count)
                   VALUES (%s, 'fixture', %s, %s, %s, 1) RETURNING fetch_id""",
                (event_id, now, digest, HTML),
            )
            event_fetch_id = cur.fetchone()[0]
            cur.execute(
                """INSERT INTO raw.bout
                   (fight_id, event_id, detail_url, bout_order,
                    first_seen_at, last_seen_at, source_fetch_id)
                   VALUES (%s, %s, %s, 1, %s, %s, %s)""",
                (fight_id, event_id, work.detail_url, now, now, event_fetch_id),
            )

    assert [item.fight_id for item in pending_bout_details(DATABASE_URL)] == [fight_id]
    record_unavailable_fight_details(DATABASE_URL, work, UNAVAILABLE_HTML)
    assert pending_bout_details(DATABASE_URL) == []
    assert [item.fight_id for item in pending_bout_details(
        DATABASE_URL, retry_unavailable=True
    )] == [fight_id]
    record_unavailable_fight_details(DATABASE_URL, work, UNAVAILABLE_HTML)
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT count(*), min(content_sha256) FROM raw.bout_detail_unavailable"
            )
            assert cur.fetchone() == (1, sha256(UNAVAILABLE_HTML.encode()).hexdigest())

    parsed = parse_fight_details(fight_id, HTML)
    first = load_fight_details(DATABASE_URL, work, HTML, parsed)
    assert (first.fighter_totals, first.round_rows) == (2, 4)
    assert pending_bout_details(DATABASE_URL) == []
    second = load_fight_details(DATABASE_URL, work, HTML, parsed)
    assert second.fetch_id == first.fetch_id

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT (SELECT count(*) FROM raw.bout_detail_fetch),
                          (SELECT count(*) FROM raw.bout_detail_unavailable),
                          (SELECT count(*) FROM raw.bout_fighter_totals),
                          (SELECT count(*) FROM raw.bout_fighter_round_stats)"""
            )
            assert cur.fetchone() == (1, 0, 2, 4)
            cur.execute(
                """SELECT sig_str_landed, head_landed, control_seconds
                   FROM raw.bout_fighter_totals WHERE fight_id = %s AND fighter_id = %s""",
                (fight_id, "aaaaaaaaaaaaaaaa"),
            )
            assert cur.fetchone() == (23, 11, 18)

    bad = replace(parsed, rounds=(replace(parsed.rounds[0], round_number=0), *parsed.rounds[1:]))
    with pytest.raises(psycopg.Error):
        load_fight_details(DATABASE_URL, work, HTML, bad)
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM raw.bout_fighter_round_stats WHERE fight_id = %s", (fight_id,))
            assert cur.fetchone()[0] == 4
