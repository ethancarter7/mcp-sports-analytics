import asyncio

import pytest
from pathlib import Path

from ufc_ingest.bouts import details_collector
from ufc_ingest.bouts.details_storage import BoutWork


UNAVAILABLE_HTML = (Path(__file__).parent / "fixtures" / "fight_stats_unavailable.html").read_text()


class HangingTab:
    def __init__(self, hang_on: str):
        self.hang_on = hang_on

    async def get(self, _url):
        if self.hang_on == "navigation":
            await asyncio.sleep(60)

    async def get_content(self):
        if self.hang_on == "content":
            await asyncio.sleep(60)
        return ""


@pytest.mark.parametrize("hang_on", ["navigation", "content"])
def test_hanging_browser_operation_times_out(monkeypatch, hang_on):
    monkeypatch.setattr(details_collector, "MAX_ATTEMPTS", 1)
    monkeypatch.setattr(details_collector, "NAVIGATION_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(details_collector, "CONTENT_TIMEOUT_SECONDS", 0.01)
    work = BoutWork("fight-id", "https://ufcstats.com/fight-details/fight-id")

    with pytest.raises(RuntimeError, match="failed after 1 attempts") as error:
        asyncio.run(details_collector._fetch_fight(HangingTab(hang_on), work))

    assert isinstance(error.value.__cause__, TimeoutError)


def test_unavailable_fight_returns_without_retrying():
    class UnavailableTab:
        def __init__(self):
            self.visits = 0

        async def get(self, _url):
            self.visits += 1

        async def get_content(self):
            return UNAVAILABLE_HTML

    tab = UnavailableTab()
    work = BoutWork("635fbf57001897c7", "https://ufcstats.com/fight-details/635fbf57001897c7")
    html, parsed = asyncio.run(details_collector._fetch_fight(tab, work))
    assert html == UNAVAILABLE_HTML
    assert parsed is None
    assert tab.visits == 1
