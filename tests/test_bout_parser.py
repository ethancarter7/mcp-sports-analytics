from pathlib import Path

import pytest

from ufc_ingest.bouts.parser import BoutParseError, parse_bout_links


FIXTURE = (Path(__file__).parent / "fixtures" / "event_details.html").read_text()


def test_parses_ordered_bout_ids():
    bouts = parse_bout_links(FIXTURE)
    assert [(bout.fight_id, bout.bout_order) for bout in bouts] == [
        ("1111aaaabbbb2222", 1),
        ("3333ccccdddd4444", 2),
    ]
    assert bouts[0].detail_url == "https://ufcstats.com/fight-details/1111aaaabbbb2222"


def test_supports_older_absolute_data_link():
    html = '<tr class="js-fight-details-click" data-link="http://ufcstats.com/fight-details/1111aaaabbbb2222"></tr>'
    assert parse_bout_links(html)[0].fight_id == "1111aaaabbbb2222"


def test_rejects_empty_page():
    with pytest.raises(BoutParseError, match="No bout rows"):
        parse_bout_links("<html>Checking your browser...</html>")


def test_rejects_invalid_url_without_partial_result():
    with pytest.raises(BoutParseError, match="Invalid bout URL"):
        parse_bout_links(FIXTURE.replace("/fight-details/3333ccccdddd4444", "https://example.com/fight-details/3333ccccdddd4444"))


def test_rejects_duplicate_bout_id():
    with pytest.raises(BoutParseError, match="Duplicate bout ID"):
        parse_bout_links(FIXTURE.replace("3333ccccdddd4444", "1111aaaabbbb2222"))
