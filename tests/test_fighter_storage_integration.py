"""Exercise discovery, resumption, refresh and rollback on a disposable database."""

from dataclasses import replace
from datetime import date, datetime
import os
from pathlib import Path

import psycopg
import pytest

from ufc_ingest.bouts.details_parser import parse_fight_details
from ufc_ingest.bouts.details_storage import BoutWork, load_fight_details
from ufc_ingest.bouts.parser import parse_bout_links
from ufc_ingest.bouts.storage import EventWork, load_bouts
from ufc_ingest.bouts.summary_parser import BoutSummary
from ufc_ingest.bouts.summary_storage import SummaryFetch, load_bout_summary
from ufc_ingest.events.parser import Event
from ufc_ingest.events.storage import load_events
from ufc_ingest.fighters.parser import parse_fighter_profile
from ufc_ingest.fighters.storage import EDMONTON, load_fighter_profile, pending_fighter_ids


DB = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB, reason="TEST_DATABASE_URL not set")
FIXTURES = Path(__file__).parent / "fixtures"


def test_discover_resume_and_refresh_fighter_profiles():
    with psycopg.connect(DB) as conn:
        assert conn.info.dbname.endswith("_test")
        conn.execute("TRUNCATE raw.source_page, raw.fighter_detail_fetch CASCADE")

    event = Event("1234", "fixture", "Fixture", date(2020, 1, 1), "Fixture")
    load_events(DB, "fixture", "index", [event])
    event_html = """<table><tr class="row-clickable" data-link="/fight-details/1111222233334444">
        <td><a href="/fighter-details/009341ed974bad72"></a></td></tr></table>"""
    links = parse_bout_links(event_html)
    bout = links[0]
    result = load_bouts(DB, EventWork(event.event_id, event.detail_url), event_html, links)
    summary = BoutSummary(bout.fight_id, fighter_1_id="aaaaaaaaaaaaaaaa",
                          fighter_2_id="cccccccccccccccc")
    load_bout_summary(DB, SummaryFetch(result.fetch_id, event.event_id, event_html), [summary])
    details = (FIXTURES / "fight_details.html").read_text()
    load_fight_details(DB, BoutWork(bout.fight_id, bout.detail_url), details,
                       parse_fight_details(bout.fight_id, details))

    ids = ["009341ed974bad72", "aaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbb", "cccccccccccccccc"]
    assert pending_fighter_ids(DB) == ids
    html = (FIXTURES / "fighter_profile.html").read_text()
    profile = parse_fighter_profile(ids[0], html)
    first = load_fighter_profile(DB, profile, html)
    assert load_fighter_profile(DB, profile, html) == first
    assert pending_fighter_ids(DB) == ids[1:]
    assert pending_fighter_ids(DB, limit=1) == ids[1:2]
    assert pending_fighter_ids(DB, force=True) == ids

    changed = html.replace("32-7-1", "33-7-1")
    latest = load_fighter_profile(DB, parse_fighter_profile(ids[0], changed), changed)
    assert latest != first
    with pytest.raises(psycopg.errors.CheckViolation):
        load_fighter_profile(DB, replace(profile, wins=-1), html + "invalid")
    with psycopg.connect(DB) as conn:
        assert conn.execute("SELECT count(*) FROM raw.fighter_detail_fetch").fetchone() == (2,)
        assert conn.execute(
            "SELECT fighter_id, wins, source_fetch_id FROM raw.fighter_profile"
        ).fetchall() == [(ids[0], 33, latest)]

    # The first ID is only in HTML, the third only in totals, the fourth only in
    # the summary. The second occurs in both structured sources and is still new.
    for fighter_id in ids[2:]:
        load_fighter_profile(DB, replace(profile, fighter_id=fighter_id), html)
    assert pending_fighter_ids(DB, refresh_active=True) == [ids[1]]
    with psycopg.connect(DB) as conn:
        # Jan 2 UTC is still the Jan 1 event date in Edmonton.
        conn.execute("UPDATE raw.fighter_profile SET updated_at = '2020-01-02 01:00:00+00'")
    assert pending_fighter_ids(DB) == [ids[1]]
    assert pending_fighter_ids(DB, refresh_active=True) == ids
    load_fighter_profile(DB, profile, html)
    assert pending_fighter_ids(DB, refresh_active=True) == ids[1:]
    with psycopg.connect(DB) as conn:
        conn.execute("UPDATE raw.event SET event_date = %s", (datetime.now(EDMONTON).date(),))
    assert pending_fighter_ids(DB, refresh_active=True) == [ids[1]]
