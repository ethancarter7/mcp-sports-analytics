"""Transactional Postgres load of a validated event-index snapshot."""

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256

import psycopg

from ufc_ingest.events.parser import Event


@dataclass(frozen=True)
class LoadResult:
    fetched: int
    inserted: int
    updated: int
    fetch_id: int


def load_events(database_url: str, source_url: str, html: str, events: list[Event]) -> LoadResult:
    if not events:
        raise ValueError("Refusing to load an empty event index")

    fetched_at = datetime.now(timezone.utc)
    digest = sha256(html.encode("utf-8")).hexdigest()
    ids = [event.event_id for event in events]

    with psycopg.connect(database_url) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM raw.event")
                previous_count = cur.fetchone()[0]
                if previous_count and len(events) < previous_count:
                    raise ValueError(
                        f"Refusing event index with fewer events ({len(events)}) "
                        f"than the existing registry ({previous_count})"
                    )
                cur.execute(
                    """INSERT INTO raw.source_page
                       (source_url, fetched_at, content_sha256, html, event_count)
                       VALUES (%s, %s, %s, %s, %s) RETURNING fetch_id""",
                    (source_url, fetched_at, digest, html, len(events)),
                )
                fetch_id = cur.fetchone()[0]
                cur.execute("SELECT event_id FROM raw.event WHERE event_id = ANY(%s)", (ids,))
                existing_ids = {row[0] for row in cur.fetchall()}
                cur.executemany(
                    """INSERT INTO raw.event
                       (event_id, detail_url, event_name, event_date, location,
                        first_seen_at, last_seen_at, source_fetch_id)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT (event_id) DO UPDATE SET
                         detail_url = EXCLUDED.detail_url,
                         event_name = EXCLUDED.event_name,
                         event_date = EXCLUDED.event_date,
                         location = EXCLUDED.location,
                         last_seen_at = EXCLUDED.last_seen_at,
                         source_fetch_id = EXCLUDED.source_fetch_id""",
                    [
                        (
                            event.event_id,
                            event.detail_url,
                            event.event_name,
                            event.event_date,
                            event.location,
                            fetched_at,
                            fetched_at,
                            fetch_id,
                        )
                        for event in events
                    ],
                )

    return LoadResult(len(events), len(events) - len(existing_ids), len(existing_ids), fetch_id)
