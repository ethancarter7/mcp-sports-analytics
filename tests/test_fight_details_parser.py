from pathlib import Path

import pytest

from ufc_ingest.bouts.details_parser import (
    FightDetailsParseError, fight_stats_unavailable, parse_fight_details,
)


HTML = (Path(__file__).parent / "fixtures" / "fight_details.html").read_text()
UNAVAILABLE_HTML = (Path(__file__).parent / "fixtures" / "fight_stats_unavailable.html").read_text()
FIGHT_ID = "7de3df8199eafe71"


def test_parses_two_fighter_totals_and_rounds_from_saved_page():
    parsed = parse_fight_details(FIGHT_ID, HTML)
    assert parsed.fight_id == FIGHT_ID
    assert parsed.round_count == 2
    assert len(parsed.totals) == 2
    assert len(parsed.rounds) == 4
    first, second = parsed.totals
    assert (first.fighter_id, first.fighter_name, first.fighter_order) == (
        "aaaaaaaaaaaaaaaa", "Fighter A", 1,
    )
    assert (second.fighter_id, second.fighter_name, second.fighter_order) == (
        "bbbbbbbbbbbbbbbb", "Fighter B", 2,
    )
    assert (first.metrics.knockdowns, second.metrics.knockdowns) == (0, 1)
    assert (first.metrics.sig_str_landed, first.metrics.sig_str_attempted) == (23, 45)
    assert (second.metrics.sig_str_landed, second.metrics.sig_str_attempted) == (48, 94)
    assert (first.metrics.head_landed, first.metrics.head_attempted) == (11, 31)
    assert (first.metrics.control_seconds, second.metrics.control_seconds) == (18, 8)
    assert [(row.round_number, row.fighter_id) for row in parsed.rounds] == [
        (1, first.fighter_id), (1, second.fighter_id),
        (2, first.fighter_id), (2, second.fighter_id),
    ]
    assert parsed.rounds[0].metrics.sig_str_landed == 11


def test_missing_control_time_is_nullable():
    parsed = parse_fight_details(FIGHT_ID, HTML.replace("0:18", "--"))
    assert parsed.totals[0].metrics.control_seconds is None


def test_rejects_challenge_or_incomplete_page():
    with pytest.raises(FightDetailsParseError, match="Expected four statistics tables"):
        parse_fight_details(FIGHT_ID, "<html><title>Loading…</title></html>")


def test_recognizes_explicitly_unavailable_round_statistics():
    assert fight_stats_unavailable(UNAVAILABLE_HTML)
    assert not fight_stats_unavailable(HTML)
    assert not fight_stats_unavailable("<title>UFC Stats</title>Round-by-round stats not currently available.")
    with pytest.raises(FightDetailsParseError):
        parse_fight_details(FIGHT_ID, UNAVAILABLE_HTML)


def test_rejects_disagreement_between_stat_tables():
    with pytest.raises(FightDetailsParseError, match="differs between statistics tables"):
        parse_fight_details(FIGHT_ID, HTML.replace("23 of 45", "22 of 45", 1))
