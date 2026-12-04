from pathlib import Path

import pytest

from ufc_ingest.events.parser import EventParseError, parse_events


FIXTURE = (Path(__file__).parent / "fixtures" / "events.html").read_text()


def test_parses_events_with_source_ids():
    events = parse_events(FIXTURE)
    assert [event.event_id for event in events] == ["abc123", "def456"]
    assert events[0].event_name == "UFC Example 1"
    assert events[0].event_date.isoformat() == "2026-11-22"
    assert events[0].location == "Las Vegas, Nevada"


def test_rejects_missing_field_instead_of_dropping_row():
    html = FIXTURE.replace("New York, New York", "")
    with pytest.raises(EventParseError, match="Missing location"):
        parse_events(html)


def test_rejects_duplicate_ids():
    html = FIXTURE.replace("def456", "abc123")
    with pytest.raises(EventParseError, match="Duplicate event ID"):
        parse_events(html)


def test_rejects_challenge_page():
    with pytest.raises(EventParseError, match="No event links"):
        parse_events("<html>Checking your browser...</html>")
