from pathlib import Path

import pytest

from ufc_ingest.bouts.parser import BoutParseError
from ufc_ingest.bouts.summary_parser import parse_bout_summary


HTML = (Path(__file__).parent / "fixtures" / "bout_summary.html").read_text()


def test_parses_winner_fighters_summary_and_title_marker():
    rows = parse_bout_summary(HTML)
    assert len(rows) == 4
    first = rows[0]
    assert first.fight_id == "1111aaaabbbb2222"
    assert (first.fighter_1_id, first.fighter_1_name) == ("aaaaaaaa11111111", "Fighter One")
    assert (first.fighter_2_id, first.fighter_2_name) == ("bbbbbbbb22222222", "Fighter Two")
    assert (first.outcome, first.winner_fighter_id) == ("win", first.fighter_1_id)
    assert (first.weight_class, first.method, first.method_detail) == (
        "Light Heavyweight", "KO/TKO", "Punch",
    )
    assert (first.finish_round, first.finish_time_seconds, first.is_title_fight) == (2, 298, True)
    assert (first.fighter_1_kd, first.fighter_2_kd) == (1, 0)
    assert (first.fighter_1_str, first.fighter_2_str) == (48, 23)
    assert (first.fighter_1_td, first.fighter_2_td) == (0, 2)
    assert (first.fighter_1_sub, first.fighter_2_sub) == (0, 1)
    assert first.parse_status == "complete"


def test_draw_no_contest_and_source_missing_values():
    draw, no_contest = parse_bout_summary(HTML)[1:3]
    assert (draw.outcome, draw.winner_fighter_id) == ("draw", None)
    assert draw.fighter_1_kd is None
    assert draw.method_detail is None
    assert draw.is_title_fight is False
    assert draw.parse_status == "complete"
    assert (no_contest.outcome, no_contest.winner_fighter_id) == ("no_contest", None)
    assert no_contest.finish_time_seconds == 105
    assert no_contest.parse_status == "complete"


def test_incomplete_row_keeps_fight_id_and_reports_missing_fields():
    partial = parse_bout_summary(HTML)[3]
    assert partial.fight_id == "7777aaaabbbb8888"
    assert partial.fighter_1_id is None
    assert partial.finish_round is None
    assert partial.parse_status == "partial"
    assert "expected_10_cells_got_0" in partial.parse_issues
    assert "expected_2_fighter_links_got_0" in partial.parse_issues


def test_invalid_fight_url_fails_whole_page():
    with pytest.raises(BoutParseError, match="Invalid bout URL"):
        parse_bout_summary(HTML.replace("/fight-details/5555eeeeffff6666", "https://other.example/fight-details/5555eeeeffff6666"))
