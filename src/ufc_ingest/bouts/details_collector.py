"""Rate-limited browser collection of individual UFCStats fight pages."""

import asyncio
import logging
import os
import time

import nodriver as uc

from ufc_ingest.bouts.details_parser import (
    FightDetailsParseError,
    fight_stats_unavailable,
    parse_fight_details,
)
from ufc_ingest.bouts.details_storage import (
    BoutWork,
    load_fight_details,
    pending_bout_details,
    record_unavailable_fight_details,
)


logger = logging.getLogger(__name__)
PAGE_TIMEOUT_SECONDS = 30
NAVIGATION_TIMEOUT_SECONDS = 30
CONTENT_TIMEOUT_SECONDS = 10
MAX_ATTEMPTS = 3
PAGE_DELAY_SECONDS = 2
BROWSER_RECYCLE_EVERY = 500


async def _new_browser():
    browser = await uc.start(
        browser_executable_path=os.environ.get("UFC_CHROME_PATH", "/usr/bin/chromium"),
        headless=False,
        browser_args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    try:
        tab = await asyncio.wait_for(browser.get("about:blank"), timeout=NAVIGATION_TIMEOUT_SECONDS)
        return browser, tab
    except Exception:
        browser.stop()
        raise


async def _fetch_fight(tab, work: BoutWork):
    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            await asyncio.wait_for(tab.get(work.detail_url), timeout=NAVIGATION_TIMEOUT_SECONDS)
            deadline = time.monotonic() + PAGE_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                html = await asyncio.wait_for(tab.get_content(), timeout=CONTENT_TIMEOUT_SECONDS)
                try:
                    return html, parse_fight_details(work.fight_id, html)
                except FightDetailsParseError as exc:
                    if fight_stats_unavailable(html):
                        return html, None
                    last_error = exc
                await asyncio.sleep(2)
            raise TimeoutError(f"Fight page did not yield complete statistics: {last_error}")
        except Exception as exc:
            last_error = exc
            logger.warning(
                "Fight %s attempt %d/%d failed: %s",
                work.fight_id, attempt, MAX_ATTEMPTS, exc,
            )
            if attempt < MAX_ATTEMPTS:
                await asyncio.sleep(5 * attempt)
    raise RuntimeError(f"Fight {work.fight_id} failed after {MAX_ATTEMPTS} attempts") from last_error


async def backfill_fight_details(
    database_url: str, limit: int | None = None, retry_unavailable: bool = False
) -> None:
    bouts = pending_bout_details(database_url, limit, retry_unavailable)
    logger.info("Found %d pending fight-details pages", len(bouts))
    if not bouts:
        return

    browser, tab = await _new_browser()
    failures: list[str] = []
    try:
        for index, work in enumerate(bouts, start=1):
            if index > 1 and (index - 1) % BROWSER_RECYCLE_EVERY == 0:
                browser.stop()
                browser, tab = await _new_browser()
                logger.info("Restarted browser after %d fights", index - 1)
            try:
                try:
                    html, parsed = await _fetch_fight(tab, work)
                except Exception:
                    logger.warning("Fight %s failed; retrying in a fresh browser", work.fight_id)
                    browser.stop()
                    browser, tab = await _new_browser()
                    html, parsed = await _fetch_fight(tab, work)
                if parsed is None:
                    record_unavailable_fight_details(database_url, work, html)
                    logger.info(
                        "Fight %d/%d %s: round statistics unavailable at source",
                        index, len(bouts), work.fight_id,
                    )
                else:
                    result = load_fight_details(database_url, work, html, parsed)
                    logger.info(
                        "Fight %d/%d %s: totals=%d rounds=%d fetch_id=%d",
                        index, len(bouts), work.fight_id,
                        result.fighter_totals, result.round_rows, result.fetch_id,
                    )
            except Exception:
                failures.append(work.fight_id)
                logger.exception("Fight %s could not be stored", work.fight_id)
            if index < len(bouts):
                await asyncio.sleep(PAGE_DELAY_SECONDS)
    finally:
        browser.stop()
    if failures:
        raise RuntimeError(
            f"{len(failures)} fight-details pages failed; rerun to retry: {', '.join(failures[:20])}"
        )
