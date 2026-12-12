"""Discover distinct fighters and commit each profile with its source snapshot."""

from dataclasses import asdict, fields
from datetime import datetime, timezone
from hashlib import sha256
import re

import psycopg

from ufc_ingest.fighters.parser import BASE_URL, ID_PATTERN, FighterProfile, event_fighter_ids


def profile_url(fighter_id: str) -> str:
    return f"{BASE_URL}fighter-details/{fighter_id}"


def pending_fighter_ids(
    database_url: str, limit: int | None = None, force: bool = False
) -> list[str]:
    if limit is not None and limit < 1:
        raise ValueError("limit must be a positive integer")
    with psycopg.connect(database_url) as conn:
        rows = conn.execute(
            """SELECT fighter_1_id FROM raw.bout_summary
               UNION SELECT fighter_2_id FROM raw.bout_summary
               UNION SELECT fighter_id FROM raw.bout_fighter_totals"""
        )
        ids = {value.lower() for (value,) in rows if value and ID_PATTERN.fullmatch(value)}
        # Stream each saved event once. Only parse the DOM when a link might add an ID.
        with conn.cursor(name="fighter_links") as cur:
            cur.itersize = 20
            cur.execute(
                """SELECT f.html, b.fights
                   FROM raw.event_detail_fetch f
                   JOIN (SELECT source_fetch_id, array_agg(lower(fight_id)) AS fights
                         FROM raw.bout GROUP BY source_fetch_id) b
                     ON f.fetch_id = b.source_fetch_id"""
            )
            for html, fights in cur:
                candidates = re.finditer(r"fighter-details/([0-9a-fA-F]{16})", html)
                if any(m[1].lower() not in ids for m in candidates):
                    ids.update(event_fighter_ids(html, set(fights)))
        if not force:
            ids.difference_update(row[0] for row in conn.execute(
                "SELECT fighter_id FROM raw.fighter_profile"
            ))
    return sorted(ids)[:limit]


_COLUMNS = [field.name for field in fields(FighterProfile)] + [
    "parse_status", "source_fetch_id", "updated_at",
]
_UPSERT = f"""
    INSERT INTO raw.fighter_profile ({', '.join(_COLUMNS)})
    VALUES ({', '.join(f'%({col})s' for col in _COLUMNS)})
    ON CONFLICT (fighter_id) DO UPDATE SET
    {', '.join(f'{col} = EXCLUDED.{col}' for col in _COLUMNS if col != 'fighter_id')}
"""


def load_fighter_profile(database_url: str, profile: FighterProfile, html: str) -> int:
    digest = sha256(html.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    with psycopg.connect(database_url) as conn:
        inserted = conn.execute(
            """INSERT INTO raw.fighter_detail_fetch
               (fighter_id, source_url, fetched_at, content_sha256, html)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (fighter_id, content_sha256) DO NOTHING
               RETURNING fetch_id""",
            (profile.fighter_id, profile_url(profile.fighter_id), now, digest, html),
        ).fetchone()
        if not inserted:
            inserted = conn.execute(
                """SELECT fetch_id FROM raw.fighter_detail_fetch
                   WHERE fighter_id = %s AND content_sha256 = %s""",
                (profile.fighter_id, digest),
            ).fetchone()
        fetch_id = inserted[0]
        conn.execute(_UPSERT, {
            **asdict(profile), "parse_issues": list(profile.parse_issues),
            "source_fetch_id": fetch_id, "updated_at": now, "parse_status": profile.parse_status,
        })
    return fetch_id
