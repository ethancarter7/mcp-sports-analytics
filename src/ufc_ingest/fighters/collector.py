"""Rate-limited, resumable collection of UFCStats fighter profiles."""

import asyncio
import json
import logging

from ufc_ingest.browser import new_browser
from ufc_ingest.fighters.parser import ProfileParseError, detail_id, parse_fighter_profile
from ufc_ingest.fighters.storage import load_fighter_profile, pending_fighter_ids, profile_url


logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
PAGE_DELAY_SECONDS = 2
BROWSER_RECYCLE_EVERY = 500


async def _fetch_profile(tab, fighter_id: str):
    await asyncio.wait_for(tab.get(profile_url(fighter_id)), timeout=30)
    async with asyncio.timeout(30):
        while True:
            # Read the URL and HTML together so a stale tab cannot mislabel a fighter.
            snapshot = await asyncio.wait_for(
                tab.evaluate("JSON.stringify([location.href, document.documentElement.outerHTML])"),
                timeout=10,
            )
            url, html = json.loads(snapshot)
            if detail_id(url, "fighter-details") == fighter_id:
                try:
                    return html, parse_fighter_profile(fighter_id, html)
                except ProfileParseError as exc:
                    logger.debug("Waiting for %s: %s", fighter_id, exc)
            await asyncio.sleep(2)


async def backfill_fighter_profiles(
    database_url: str, limit: int | None = None, force: bool = False,
    refresh_active: bool = False,
) -> None:
    ids = pending_fighter_ids(database_url, limit, force, refresh_active)
    logger.info("Selected %d fighter profiles", len(ids))
    browser = None
    failures = []
    try:
        for index, fighter_id in enumerate(ids, start=1):
            if index > 1:
                await asyncio.sleep(PAGE_DELAY_SECONDS)
            if browser and (index - 1) % BROWSER_RECYCLE_EVERY == 0:
                browser.stop()
                browser = None
            for attempt in range(1, MAX_ATTEMPTS + 1):
                if browser is None:
                    browser, tab = await new_browser()
                try:
                    html, profile = await _fetch_profile(tab, fighter_id)
                    break
                except Exception as exc:
                    logger.warning("Profile %s attempt %d/%d failed: %r",
                                   fighter_id, attempt, MAX_ATTEMPTS, exc)
                    browser.stop()
                    browser = None
                    if attempt < MAX_ATTEMPTS:
                        await asyncio.sleep(5 * attempt)
            else:
                failures.append(fighter_id)
                continue

            fetch_id = load_fighter_profile(database_url, profile, html)
            logger.info("Profile %d/%d %s: %s fetch_id=%d",
                        index, len(ids), fighter_id, profile.parse_status, fetch_id)
    finally:
        if browser:
            browser.stop()
    if failures:
        raise RuntimeError(f"{len(failures)} fighter profiles failed: {', '.join(failures[:20])}")
