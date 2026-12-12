import asyncio
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from ufc_ingest.fighters import collector
from ufc_ingest.fighters.parser import ProfileParseError, event_fighter_ids, parse_fighter_profile


HTML = (Path(__file__).parent / "fixtures" / "fighter_profile.html").read_text()
FIGHTER = "009341ed974bad72"


def test_parse_profile():
    p = parse_fighter_profile(FIGHTER, HTML)
    assert p.fighter_name == "Jiri Prochazka" and p.nickname is None
    assert (p.wins, p.losses, p.draws, p.no_contests) == (32, 7, 1, None)
    assert (p.height_inches, p.weight_lbs, p.reach_inches) == (75, 205, 80)
    assert (p.stance, p.date_of_birth) == ("Orthodox", date(1992, 10, 14))
    assert (p.sig_str_landed_per_min, p.sig_str_absorbed_per_min) == (
        Decimal("5.29"), Decimal("5.58"),
    )
    assert (p.sig_str_accuracy_pct, p.sig_str_defense_pct) == (55, 45)
    assert (p.takedown_accuracy_pct, p.takedown_defense_pct) == (60, 68)
    assert (p.takedown_avg_per_15_min, p.submission_avg_per_15_min) == (
        Decimal("0.44"), Decimal("0.1"),
    )
    assert p.parse_status == "complete"


def test_partial_profile_preserves_zeros_nickname_and_no_contests():
    html = HTML.replace("32-7-1", "28-1-0 (1 NC)").replace(
        "</h2>", '</h2><p class="b-content__Nickname">Bones</p>'
    ).replace('80"', "--").replace("Orthodox", "").replace("Oct 14, 1992", "--")
    p = parse_fighter_profile(FIGHTER, html.replace("55%", "0%").replace("0.44", "0.00"))
    assert (p.nickname, p.draws, p.no_contests) == ("Bones", 0, 1)
    assert p.sig_str_accuracy_pct == p.takedown_avg_per_15_min == 0
    assert p.stance is p.reach_inches is p.date_of_birth is None
    assert p.parse_status == "partial"
    assert set(p.parse_issues) == {"reach_missing", "stance_missing", "dob_missing"}


@pytest.mark.parametrize("html", ["<title>Checking your browser</title>", HTML.split("SLpM")[0]])
def test_incomplete_page_is_retryable(html):
    with pytest.raises(ProfileParseError):
        parse_fighter_profile(FIGHTER, html)


def test_only_links_in_registered_bouts_are_discovered():
    html = f"""<table><tr class="row-clickable" data-link="/fight-details/aaaaaaaaaaaaaaaa">
    <td><a href="/fighter-details/{FIGHTER}"></a>
    <a href="https://wrong.example/fighter-details/bbbbbbbbbbbbbbbb">Other</a></td></tr>
    <tr class="row-clickable" data-href="/fight-details/cccccccccccccccc">
    <td><a href="/fighter-details/dddddddddddddddd">Unregistered</a></td></tr></table>"""
    assert event_fighter_ids(html, {"aaaaaaaaaaaaaaaa"}) == {FIGHTER}


def test_stale_page_and_loading_screen_are_never_stored(monkeypatch):
    url = collector.profile_url(FIGHTER)
    tab = AsyncMock()
    tab.evaluate.side_effect = [
        json.dumps([collector.profile_url("bbbbbbbbbbbbbbbb"), HTML.replace("Jiri", "Other")]),
        json.dumps([url, "<title>Loading</title>"]),
        json.dumps([url, HTML]),
    ]
    monkeypatch.setattr(collector.asyncio, "sleep", AsyncMock())
    html, profile = asyncio.run(collector._fetch_profile(tab, FIGHTER))
    assert html == HTML and profile.fighter_name == "Jiri Prochazka"
    tab.get.assert_awaited_once_with(url)


def test_exhausted_retries_leave_failure_pending_and_continue(monkeypatch):
    other = "bbbbbbbbbbbbbbbb"
    browser = Mock()
    store = Mock(return_value=1)
    fetch = AsyncMock(side_effect=[TimeoutError()] * 3 + [(HTML, parse_fighter_profile(other, HTML))])
    monkeypatch.setattr(collector, "pending_fighter_ids", lambda *_: [FIGHTER, other])
    monkeypatch.setattr(collector, "new_browser", AsyncMock(return_value=(browser, Mock())))
    monkeypatch.setattr(collector, "_fetch_profile", fetch)
    monkeypatch.setattr(collector, "load_fighter_profile", store)
    monkeypatch.setattr(collector.asyncio, "sleep", AsyncMock())
    with pytest.raises(RuntimeError, match=FIGHTER):
        asyncio.run(collector.backfill_fighter_profiles("test"))
    assert store.call_count == 1 and store.call_args.args[1].fighter_id == other
    assert fetch.await_count == 4
