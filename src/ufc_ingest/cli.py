"""CLI entry point used by Airflow and local smoke checks."""

import argparse
import logging
import os
import sys

import nodriver as uc

from ufc_ingest.bouts.collector import backfill_bouts
from ufc_ingest.bouts.details_collector import backfill_fight_details
from ufc_ingest.bouts.summary_backfill import backfill_bout_summary
from ufc_ingest.events.collector import EVENTS_URL, fetch_events_html
from ufc_ingest.events.parser import parse_events
from ufc_ingest.events.storage import load_events


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=[
            "backfill-events", "check-access", "backfill-bouts",
            "backfill-bout-summary", "backfill-fight-details",
        ],
    )
    parser.add_argument("--limit", type=int, default=None, help="Maximum pending pages")
    parser.add_argument(
        "--force", action="store_true",
        help="Reparse saved event pages even when their bout summaries are current",
    )
    parser.add_argument(
        "--retry-unavailable", action="store_true",
        help="Recheck fight pages previously marked as lacking round statistics",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)

    if args.command == "backfill-bout-summary":
        if args.retry_unavailable:
            parser.error("--retry-unavailable applies only to backfill-fight-details")
        if args.limit is not None and args.limit < 1:
            parser.error("--limit must be a positive integer")
        backfill_bout_summary(os.environ["UFC_DATABASE_URL"], args.limit, args.force)
        return
    if args.command == "backfill-fight-details":
        if args.limit is not None and args.limit < 1:
            parser.error("--limit must be a positive integer")
        if args.force:
            parser.error("--force applies only to backfill-bout-summary")
        uc.loop().run_until_complete(
            backfill_fight_details(
                os.environ["UFC_DATABASE_URL"], args.limit, args.retry_unavailable
            )
        )
        return
    if args.retry_unavailable:
        parser.error("--retry-unavailable applies only to backfill-fight-details")
    if args.force:
        parser.error("--force applies only to backfill-bout-summary")
    if args.command == "backfill-bouts":
        if args.limit is not None and args.limit < 1:
            parser.error("--limit must be a positive integer")
        database_url = os.environ["UFC_DATABASE_URL"]
        uc.loop().run_until_complete(backfill_bouts(database_url, args.limit))
        return
    if args.limit is not None:
        parser.error("--limit applies only to backfill-bouts, backfill-bout-summary, and backfill-fight-details")

    html = uc.loop().run_until_complete(fetch_events_html())
    events = parse_events(html)
    logging.info("Validated %d completed events", len(events))
    if args.command == "check-access":
        return

    database_url = os.environ["UFC_DATABASE_URL"]
    result = load_events(database_url, EVENTS_URL, html, events)
    logging.info(
        "Event backfill complete: fetched=%d inserted=%d updated=%d fetch_id=%d rejected=0",
        result.fetched, result.inserted, result.updated, result.fetch_id,
    )


if __name__ == "__main__":
    main()
