"""Browser collection for the completed-events index."""

import asyncio
import os
import time

import nodriver as uc

from ufc_ingest.events.parser import EventParseError, parse_events


EVENTS_URL = "http://ufcstats.com/statistics/events/completed?page=all"
MIN_EXPECTED_EVENTS = 100


async def fetch_events_html(timeout_seconds: int = 45) -> str:
    browser = await uc.start(
        browser_executable_path=os.environ.get("UFC_CHROME_PATH", "/usr/bin/chromium"),
        headless=False,
        browser_args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    try:
        tab = await asyncio.wait_for(browser.get(EVENTS_URL), timeout=timeout_seconds)
        deadline = time.monotonic() + timeout_seconds
        last_error = "Page did not load"
        while time.monotonic() < deadline:
            html = await asyncio.wait_for(tab.get_content(), timeout=10)
            try:
                events = parse_events(html)
                if len(events) >= MIN_EXPECTED_EVENTS:
                    return html
                last_error = f"Only {len(events)} events found; expected at least {MIN_EXPECTED_EVENTS}"
            except EventParseError as exc:
                last_error = str(exc)
            await asyncio.sleep(2)
        raise RuntimeError(f"UFCStats event index unavailable after {timeout_seconds}s: {last_error}")
    finally:
        browser.stop()
