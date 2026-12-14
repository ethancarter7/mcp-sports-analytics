"""Resumable, single-tab event detail backfill."""

import asyncio
import logging
import os
import time

import nodriver as uc

from ufc_ingest.bouts.parser import BoutLink, BoutParseError, parse_bout_links
from ufc_ingest.bouts.storage import EventWork, load_bouts, pending_events


logger = logging.getLogger(__name__)
PAGE_TIMEOUT_SECONDS = 30
MAX_ATTEMPTS = 3
PAGE_DELAY_SECONDS = 2


async def _fetch_event_html(tab, event: EventWork) -> tuple[str, list[BoutLink]]:
    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            await asyncio.wait_for(tab.get(event.detail_url), timeout=PAGE_TIMEOUT_SECONDS)
            deadline = time.monotonic() + PAGE_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                html = await asyncio.wait_for(tab.get_content(), timeout=10)
                try:
                    bouts = parse_bout_links(html)
                    return html, bouts
                except BoutParseError as exc:
                    last_error = exc
                await asyncio.sleep(2)
            raise TimeoutError(f"Event page did not yield bout links: {last_error}")
        except Exception as exc:
            last_error = exc
            logger.warning(
                "Event %s attempt %d/%d failed: %s",
                event.event_id, attempt, MAX_ATTEMPTS, exc,
            )
            if attempt < MAX_ATTEMPTS:
                await asyncio.sleep(5 * attempt)
    raise RuntimeError(f"Event {event.event_id} failed after {MAX_ATTEMPTS} attempts") from last_error


async def backfill_bouts(database_url: str, limit: int | None = None) -> None:
    events = pending_events(database_url, limit)
    logger.info("Found %d pending completed event pages", len(events))
    if not events:
        return

    browser = await uc.start(
        browser_executable_path=os.environ.get("UFC_CHROME_PATH", "/usr/bin/chromium"),
        headless=False,
        browser_args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    try:
        tab = await browser.get("about:blank")
        for index, event in enumerate(events, start=1):
            html, bouts = await _fetch_event_html(tab, event)
            result = load_bouts(database_url, event, html, bouts)
            logger.info(
                "Event %d/%d %s: parsed=%d inserted=%d updated=%d fetch_id=%d",
                index, len(events), event.event_id,
                result.parsed, result.inserted, result.updated, result.fetch_id,
            )
            if index < len(events):
                await asyncio.sleep(PAGE_DELAY_SECONDS)
    finally:
        browser.stop()
