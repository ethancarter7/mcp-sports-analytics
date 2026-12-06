"""Rate-limited browser collection of individual UFCStats fight pages."""

import asyncio
import logging
import os
import time

import nodriver as uc

from ufc_ingest.bouts.details_parser import FightDetailsParseError, parse_fight_details
from ufc_ingest.bouts.details_storage import (
    BoutWork,
    load_fight_details,
    pending_bout_details,
)


logger = logging.getLogger(__name__)
PAGE_TIMEOUT_SECONDS = 30
MAX_ATTEMPTS = 3
PAGE_DELAY_SECONDS = 2


async def _fetch_fight(tab, work: BoutWork):
    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            await tab.get(work.detail_url)
            deadline = time.monotonic() + PAGE_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                html = await tab.get_content()
                try:
                    return html, parse_fight_details(work.fight_id, html)
                except FightDetailsParseError as exc:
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


async def backfill_fight_details(database_url: str, limit: int | None = None) -> None:
    bouts = pending_bout_details(database_url, limit)
    logger.info("Found %d pending fight-details pages", len(bouts))
    if not bouts:
        return

    browser = await uc.start(
        browser_executable_path=os.environ.get("UFC_CHROME_PATH", "/usr/bin/chromium"),
        headless=False,
        browser_args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    failures: list[str] = []
    try:
        tab = await browser.get("about:blank")
        for index, work in enumerate(bouts, start=1):
            try:
                html, parsed = await _fetch_fight(tab, work)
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
