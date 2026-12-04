"""Pending-event selection and transactional event-to-bout loading."""

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256

import psycopg

from ufc_ingest.bouts.parser import BoutLink


@dataclass(frozen=True)
class EventWork:
    event_id: str
    detail_url: str


@dataclass(frozen=True)
class BoutLoadResult:
    event_id: str
    parsed: int
    inserted: int
    updated: int
    fetch_id: int


def pending_events(database_url: str, limit: int | None = None) -> list[EventWork]:
    if limit is not None and limit < 1:
        raise ValueError("limit must be a positive integer")

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT e.event_id, e.detail_url
                   FROM raw.event AS e
                   WHERE e.event_date < (now() AT TIME ZONE 'America/Edmonton')::date
                     AND NOT EXISTS (
                         SELECT 1 FROM raw.event_detail_fetch AS f
                         WHERE f.event_id = e.event_id
                     )
                   ORDER BY e.event_date DESC, e.event_id
                   LIMIT %s""",
                (limit,),
            )
            return [EventWork(*row) for row in cur.fetchall()]


def load_bouts(
    database_url: str, event: EventWork, html: str, bouts: list[BoutLink]
) -> BoutLoadResult:
    if not bouts:
        raise ValueError("Refusing to load an empty event detail page")

    fetched_at = datetime.now(timezone.utc)
    digest = sha256(html.encode("utf-8")).hexdigest()
    fight_ids = [bout.fight_id for bout in bouts]

    with psycopg.connect(database_url) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO raw.event_detail_fetch
                       (event_id, source_url, fetched_at, content_sha256, html, bout_count)
                       VALUES (%s, %s, %s, %s, %s, %s) RETURNING fetch_id""",
                    (event.event_id, event.detail_url, fetched_at, digest, html, len(bouts)),
                )
                fetch_id = cur.fetchone()[0]
                cur.execute("SELECT fight_id FROM raw.bout WHERE fight_id = ANY(%s)", (fight_ids,))
                existing_ids = {row[0] for row in cur.fetchall()}
                cur.executemany(
                    """INSERT INTO raw.bout
                       (fight_id, event_id, detail_url, bout_order,
                        first_seen_at, last_seen_at, source_fetch_id)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT (fight_id) DO UPDATE SET
                         event_id = EXCLUDED.event_id,
                         detail_url = EXCLUDED.detail_url,
                         bout_order = EXCLUDED.bout_order,
                         last_seen_at = EXCLUDED.last_seen_at,
                         source_fetch_id = EXCLUDED.source_fetch_id""",
                    [
                        (
                            bout.fight_id,
                            event.event_id,
                            bout.detail_url,
                            bout.bout_order,
                            fetched_at,
                            fetched_at,
                            fetch_id,
                        )
                        for bout in bouts
                    ],
                )

    return BoutLoadResult(
        event.event_id,
        len(bouts),
        len(bouts) - len(existing_ids),
        len(existing_ids),
        fetch_id,
    )
