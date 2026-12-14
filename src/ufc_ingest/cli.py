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
from ufc_ingest.fighters.collector import backfill_fighter_profiles


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=[
            "backfill-events", "check-access", "backfill-bouts",
            "backfill-bout-summary", "backfill-fight-details", "backfill-fighter-profiles",
        ],
    )
    parser.add_argument("--limit", type=int, default=None, help="Maximum pending pages")
    refresh = parser.add_mutually_exclusive_group()
    refresh.add_argument(
        "--force", action="store_true",
        help="Reparse saved bout summaries or refresh already collected fighter profiles",
    )
    refresh.add_argument(
        "--refresh-active", action="store_true",
        help="Also refresh fighters with a completed bout since their last profile update",
    )
    parser.add_argument(
        "--retry-unavailable", action="store_true",
        help="Recheck fight pages previously marked as lacking round statistics",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)

    if args.refresh_active and args.command != "backfill-fighter-profiles":
        parser.error("--refresh-active applies only to backfill-fighter-profiles")
    if args.retry_unavailable and args.command != "backfill-fight-details":
        parser.error("--retry-unavailable applies only to backfill-fight-details")
    if args.force and args.command not in {"backfill-bout-summary", "backfill-fighter-profiles"}:
        parser.error("--force applies only to backfill-bout-summary and backfill-fighter-profiles")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be a positive integer")
    if args.command == "backfill-fighter-profiles":
        uc.loop().run_until_complete(
            backfill_fighter_profiles(
                os.environ["UFC_DATABASE_URL"], args.limit, args.force, args.refresh_active
            )
        )
        return
    if args.command == "backfill-bout-summary":
        backfill_bout_summary(os.environ["UFC_DATABASE_URL"], args.limit, args.force)
        return
    if args.command == "backfill-fight-details":
        uc.loop().run_until_complete(
            backfill_fight_details(
                os.environ["UFC_DATABASE_URL"], args.limit, args.retry_unavailable
            )
        )
        return
    if args.command == "backfill-bouts":
        database_url = os.environ["UFC_DATABASE_URL"]
        uc.loop().run_until_complete(backfill_bouts(database_url, args.limit))
        return
    if args.limit is not None:
        parser.error("--limit is only available on bout and fighter backfills")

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
