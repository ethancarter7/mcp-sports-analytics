"""Load parsed event-page summaries into raw.bout_summary."""

from dataclasses import dataclass, fields
from datetime import datetime, timezone

import psycopg

from ufc_ingest.bouts.summary_parser import BoutSummary, missing_source_row


@dataclass(frozen=True)
class SummaryFetch:
    fetch_id: int
    event_id: str
    html: str


@dataclass(frozen=True)
class SummaryLoadResult:
    event_id: str
    fetch_id: int
    inserted: int
    updated: int
    complete: int
    partial: int


DATA_COLUMNS = tuple(
    field.name for field in fields(BoutSummary)
    if field.name not in {"fight_id", "parse_issues"}
)
ALL_COLUMNS = (
    "fight_id", "source_fetch_id", *DATA_COLUMNS,
    "parse_status", "parse_issues", "parsed_at",
)
INSERT_SQL = (
    f"INSERT INTO raw.bout_summary ({', '.join(ALL_COLUMNS)}) "
    f"VALUES ({', '.join(['%s'] * len(ALL_COLUMNS))}) "
    "ON CONFLICT (fight_id) DO UPDATE SET "
    + ", ".join(
        f"{column} = EXCLUDED.{column}"
        for column in ALL_COLUMNS if column != "fight_id"
    )
)


def pending_summary_fetches(
    database_url: str, limit: int | None = None, force: bool = False
) -> list[SummaryFetch]:
    if limit is not None and limit < 1:
        raise ValueError("limit must be a positive integer")

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT f.fetch_id, f.event_id, f.html
                   FROM raw.event_detail_fetch AS f
                   WHERE EXISTS (
                       SELECT 1 FROM raw.bout AS b
                       LEFT JOIN raw.bout_summary AS s ON s.fight_id = b.fight_id
                       WHERE b.source_fetch_id = f.fetch_id
                         AND (%s OR s.fight_id IS NULL
                              OR s.source_fetch_id <> b.source_fetch_id)
                   )
                   ORDER BY f.fetch_id
                   LIMIT %s""",
                (force, limit),
            )
            return [SummaryFetch(*row) for row in cur.fetchall()]


def load_bout_summary(
    database_url: str, fetch: SummaryFetch, parsed: list[BoutSummary]
) -> SummaryLoadResult:
    parsed_by_id = {stats.fight_id: stats for stats in parsed}
    if len(parsed_by_id) != len(parsed):
        raise ValueError(f"Duplicate fight IDs in event {fetch.event_id}")

    parsed_at = datetime.now(timezone.utc)
    with psycopg.connect(database_url) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT fight_id FROM raw.bout WHERE source_fetch_id = %s ORDER BY bout_order",
                    (fetch.fetch_id,),
                )
                fight_ids = [row[0] for row in cur.fetchall()]
                if not fight_ids:
                    raise ValueError(f"No registered bouts for event {fetch.event_id}")
                unexpected = parsed_by_id.keys() - set(fight_ids)
                if unexpected:
                    raise ValueError(
                        f"Event {fetch.event_id} has unregistered fight IDs: {sorted(unexpected)}"
                    )

                stats_rows = [
                    parsed_by_id.get(fight_id, missing_source_row(fight_id))
                    for fight_id in fight_ids
                ]
                cur.execute(
                    "SELECT fight_id FROM raw.bout_summary WHERE fight_id = ANY(%s)",
                    (fight_ids,),
                )
                existing_ids = {row[0] for row in cur.fetchall()}
                cur.executemany(
                    INSERT_SQL,
                    [
                        (
                            stats.fight_id,
                            fetch.fetch_id,
                            *(getattr(stats, column) for column in DATA_COLUMNS),
                            stats.parse_status,
                            list(stats.parse_issues),
                            parsed_at,
                        )
                        for stats in stats_rows
                    ],
                )

    return SummaryLoadResult(
        event_id=fetch.event_id,
        fetch_id=fetch.fetch_id,
        inserted=len(fight_ids) - len(existing_ids),
        updated=len(existing_ids),
        complete=sum(stats.parse_status == "complete" for stats in stats_rows),
        partial=sum(stats.parse_status == "partial" for stats in stats_rows),
    )
