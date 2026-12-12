"""Resumable, transactional storage for fight-details pages and statistics."""

from dataclasses import astuple, dataclass, fields
from datetime import datetime, timezone
from hashlib import sha256

import psycopg

from ufc_ingest.bouts.details_parser import Metrics, ParsedFightDetails


@dataclass(frozen=True)
class BoutWork:
    fight_id: str
    detail_url: str


@dataclass(frozen=True)
class DetailLoadResult:
    fight_id: str
    fetch_id: int
    fighter_totals: int
    round_rows: int


METRIC_COLUMNS = tuple(field.name for field in fields(Metrics))
TOTAL_COLUMNS = (
    "fight_id", "fighter_id", "fighter_name", "fighter_order", "source_fetch_id",
    *METRIC_COLUMNS,
)
ROUND_COLUMNS = (
    "fight_id", "fighter_id", "round_number", "source_fetch_id",
    *METRIC_COLUMNS,
)
INSERT_TOTAL_SQL = (
    f"INSERT INTO raw.bout_fighter_totals ({', '.join(TOTAL_COLUMNS)}) "
    f"VALUES ({', '.join(['%s'] * len(TOTAL_COLUMNS))})"
)
INSERT_ROUND_SQL = (
    f"INSERT INTO raw.bout_fighter_round_stats ({', '.join(ROUND_COLUMNS)}) "
    f"VALUES ({', '.join(['%s'] * len(ROUND_COLUMNS))})"
)


def pending_bout_details(
    database_url: str, limit: int | None = None, retry_unavailable: bool = False
) -> list[BoutWork]:
    if limit is not None and limit < 1:
        raise ValueError("limit must be a positive integer")
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT b.fight_id, b.detail_url
                   FROM raw.bout AS b
                   JOIN raw.event AS e ON e.event_id = b.event_id
                   WHERE e.event_date < (now() AT TIME ZONE 'America/Edmonton')::date
                     AND NOT EXISTS (
                         SELECT 1 FROM raw.bout_detail_fetch AS f
                         WHERE f.fight_id = b.fight_id
                     )
                     AND (%s OR NOT EXISTS (
                         SELECT 1 FROM raw.bout_detail_unavailable AS u
                         WHERE u.fight_id = b.fight_id
                     ))
                   ORDER BY e.event_date DESC, b.bout_order, b.fight_id
                   LIMIT %s""",
                (retry_unavailable, limit),
            )
            return [BoutWork(*row) for row in cur.fetchall()]


def record_unavailable_fight_details(database_url: str, work: BoutWork, html: str) -> None:
    """Save an explicit source response with no round statistics."""
    with psycopg.connect(database_url) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT fight_id FROM raw.bout WHERE fight_id = %s FOR UPDATE",
                    (work.fight_id,),
                )
                if cur.fetchone() is None:
                    raise ValueError(f"Fight {work.fight_id} is not registered")
                cur.execute(
                    "SELECT 1 FROM raw.bout_detail_fetch WHERE fight_id = %s",
                    (work.fight_id,),
                )
                if cur.fetchone() is not None:
                    return
                cur.execute(
                    """INSERT INTO raw.bout_detail_unavailable
                       (fight_id, source_url, checked_at, content_sha256, html, reason)
                       VALUES (%s, %s, %s, %s, %s, 'round_stats_unavailable')
                       ON CONFLICT (fight_id) DO UPDATE SET
                           source_url = EXCLUDED.source_url,
                           checked_at = EXCLUDED.checked_at,
                           content_sha256 = EXCLUDED.content_sha256,
                           html = EXCLUDED.html""",
                    (
                        work.fight_id, work.detail_url, datetime.now(timezone.utc),
                        sha256(html.encode("utf-8")).hexdigest(), html,
                    ),
                )


def load_fight_details(
    database_url: str, work: BoutWork, html: str, parsed: ParsedFightDetails
) -> DetailLoadResult:
    if parsed.fight_id != work.fight_id:
        raise ValueError("Parsed fight ID does not match requested fight ID")
    if len(parsed.totals) != 2 or parsed.round_count < 1:
        raise ValueError("Refusing incomplete fight statistics")

    digest = sha256(html.encode("utf-8")).hexdigest()
    fetched_at = datetime.now(timezone.utc)
    with psycopg.connect(database_url) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT fight_id FROM raw.bout WHERE fight_id = %s FOR UPDATE",
                    (work.fight_id,),
                )
                if cur.fetchone() is None:
                    raise ValueError(f"Fight {work.fight_id} is not registered")
                cur.execute(
                    """INSERT INTO raw.bout_detail_fetch
                       (fight_id, source_url, fetched_at, content_sha256, html, round_count)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (fight_id, content_sha256) DO NOTHING
                       RETURNING fetch_id""",
                    (work.fight_id, work.detail_url, fetched_at, digest, html, parsed.round_count),
                )
                inserted = cur.fetchone()
                if inserted:
                    fetch_id = inserted[0]
                else:
                    cur.execute(
                        """SELECT fetch_id FROM raw.bout_detail_fetch
                           WHERE fight_id = %s AND content_sha256 = %s""",
                        (work.fight_id, digest),
                    )
                    fetch_id = cur.fetchone()[0]

                cur.execute(
                    "DELETE FROM raw.bout_fighter_round_stats WHERE fight_id = %s",
                    (work.fight_id,),
                )
                cur.execute(
                    "DELETE FROM raw.bout_fighter_totals WHERE fight_id = %s",
                    (work.fight_id,),
                )
                cur.executemany(
                    INSERT_TOTAL_SQL,
                    [
                        (
                            work.fight_id, row.fighter_id, row.fighter_name,
                            row.fighter_order, fetch_id, *astuple(row.metrics),
                        )
                        for row in parsed.totals
                    ],
                )
                cur.executemany(
                    INSERT_ROUND_SQL,
                    [
                        (
                            work.fight_id, row.fighter_id, row.round_number,
                            fetch_id, *astuple(row.metrics),
                        )
                        for row in parsed.rounds
                    ],
                )
                cur.execute(
                    "DELETE FROM raw.bout_detail_unavailable WHERE fight_id = %s",
                    (work.fight_id,),
                )

    return DetailLoadResult(work.fight_id, fetch_id, len(parsed.totals), len(parsed.rounds))
