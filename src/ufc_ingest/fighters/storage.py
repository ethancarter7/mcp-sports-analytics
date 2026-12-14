"""Discover distinct fighters and commit each profile with its source snapshot."""

from dataclasses import asdict, fields
from datetime import date, datetime, timezone
from hashlib import sha256
import re
from zoneinfo import ZoneInfo

import psycopg

from ufc_ingest.fighters.parser import BASE_URL, ID_PATTERN, FighterProfile, event_fighter_ids


EDMONTON = ZoneInfo("America/Edmonton")


def profile_url(fighter_id: str) -> str:
    return f"{BASE_URL}fighter-details/{fighter_id}"


def pending_fighter_ids(
    database_url: str, limit: int | None = None, force: bool = False,
    refresh_active: bool = False,
) -> list[str]:
    if limit is not None and limit < 1:
        raise ValueError("limit must be a positive integer")
    if force and refresh_active:
        raise ValueError("Choose either force or refresh_active")
    with psycopg.connect(database_url) as conn:
        # Use the same time zone data as the Airflow schedule for both dates.
        today = datetime.now(EDMONTON).date()
        saved = {} if force else {
            fid: updated_at.astimezone(EDMONTON).date()
            for fid, updated_at in conn.execute("SELECT fighter_id, updated_at FROM raw.fighter_profile")
        }

        def eligible(fighter_id: str, event_date: date) -> bool:
            return fighter_id not in saved or (
                refresh_active and saved[fighter_id] <= event_date < today
            )

        rows = conn.execute(
            """WITH participants AS (
                   SELECT fight_id, fighter_1_id AS fighter_id FROM raw.bout_summary
                   UNION ALL SELECT fight_id, fighter_2_id FROM raw.bout_summary
                   UNION ALL SELECT fight_id, fighter_id FROM raw.bout_fighter_totals
               )
               SELECT p.fighter_id, e.event_date
               FROM participants p
               JOIN raw.bout b USING (fight_id)
               JOIN raw.event e USING (event_id)
               WHERE p.fighter_id IS NOT NULL"""
        )
        ids = {
            value.lower() for value, event_date in rows
            if ID_PATTERN.fullmatch(value) and eligible(value.lower(), event_date)
        }
        # Stream each saved event once. Only parse the DOM when a link might add an ID.
        with conn.cursor(name="fighter_links") as cur:
            cur.itersize = 20
            cur.execute(
                """SELECT f.html, b.fights, e.event_date
                   FROM raw.event_detail_fetch f
                   JOIN raw.event e ON e.event_id = f.event_id
                   JOIN (SELECT source_fetch_id, array_agg(lower(fight_id)) AS fights
                         FROM raw.bout GROUP BY source_fetch_id) b
                     ON f.fetch_id = b.source_fetch_id"""
            )
            for html, fights, event_date in cur:
                candidates = re.finditer(r"fighter-details/([0-9a-fA-F]{16})", html)
                if any(m[1].lower() not in ids and eligible(m[1].lower(), event_date)
                       for m in candidates):
                    ids.update(fid for fid in event_fighter_ids(html, set(fights))
                               if eligible(fid, event_date))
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
