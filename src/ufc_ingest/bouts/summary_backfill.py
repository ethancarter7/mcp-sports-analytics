"""Replay saved event-page HTML into structured bout summaries."""

import logging

from ufc_ingest.bouts.summary_parser import parse_bout_summary
from ufc_ingest.bouts.summary_storage import load_bout_summary, pending_summary_fetches


logger = logging.getLogger(__name__)


def backfill_bout_summary(
    database_url: str, limit: int | None = None, force: bool = False
) -> None:
    fetches = pending_summary_fetches(database_url, limit=limit, force=force)
    logger.info("Found %d saved event pages to parse", len(fetches))
    complete = partial = inserted = updated = 0
    for index, fetch in enumerate(fetches, start=1):
        summaries = parse_bout_summary(fetch.html)
        result = load_bout_summary(database_url, fetch, summaries)
        complete += result.complete
        partial += result.partial
        inserted += result.inserted
        updated += result.updated
        if result.partial or index % 25 == 0 or index == len(fetches):
            logger.info(
                "Event %d/%d %s: complete=%d partial=%d inserted=%d updated=%d",
                index, len(fetches), result.event_id, result.complete, result.partial,
                result.inserted, result.updated,
            )
    logger.info(
        "Bout summary backfill complete: pages=%d complete=%d partial=%d inserted=%d updated=%d",
        len(fetches), complete, partial, inserted, updated,
    )
