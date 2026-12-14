# UFC analytics — weekly ingestion and dbt staging

The `ufc_weekly_pipeline` Airflow DAG refreshes UFCStats data every Monday at noon in Edmonton and runs `dbt build`. Five manual DAGs reuse the same ingestion tasks for individual backfills and repairs.

## Run locally

1. Copy `.env.example` to `.env`, replace `AIRFLOW_JWT_SECRET` with a random string of at least 64 characters, and set a local Postgres password if desired.
2. Run `make airflow` to start the stack and open the Airflow UI on macOS. Use `make password` to print the current login, `make status` to check containers, `make logs` to follow Airflow logs, and `make down` to stop the stack.
3. In [Airflow](http://localhost:8080), check that `ufc_weekly_pipeline` is enabled. To populate an empty installation before Monday, trigger it once. A full historical backfill can take many hours.
4. Inspect the result with `docker compose exec postgres psql -U ufc -d ufc -c 'SELECT count(*) FROM raw.event;'`.

The first Docker run creates two databases in one Postgres service, `airflow` for Airflow metadata and `ufc` for source data. The event task fetches the completed-events index once, validates all rows, and writes a source page snapshot plus event upserts in one transaction. A repeated run updates `last_seen_at` without duplicating events. A run with fewer than 100 parsed events, or fewer than the existing registry, fails without changing event rows.

The `ufc-db-migrate` Compose service applies the ingestion schemas to the existing `ufc` database on startup. Its SQL is idempotent, so restarting the stack preserves existing rows.

To connect from a desktop database viewer, choose PostgreSQL and use host `localhost`, port `5433`, database `ufc`, user `ufc`, and the `POSTGRES_PASSWORD` value from `.env` (or `local_dev_only` if unchanged). Disable SSL for this local connection. The port is bound only to your computer's loopback interface.

The Python ingestion package groups collection, parsing, and storage by entity under `src/ufc_ingest/events/`, `src/ufc_ingest/bouts/`, and `src/ufc_ingest/fighters/`. The Airflow DAGs share the entry point in `src/ufc_ingest/cli.py`.

## Weekly schedule and recovery

The schedule starts December 14, 2026 and uses `0 12 * * 1` in `America/Edmonton`. Keep your laptop awake with Docker and the scheduler running at noon. The UI may display UTC. Catchup is disabled, so Airflow won't replay every missed week.

The weekly run executes these steps in order.

1. Refresh the event index.
2. Register bouts from completed events with no saved detail page.
3. Parse missing or changed bout summaries from saved HTML.
4. Fetch missing fight statistics, skipping explicitly unavailable pages.
5. Collect missing fighter profiles and update fighters who competed since their previous refresh.
6. Run all dbt models and tests. Warnings appear in the task log. A dbt error fails the task.

Only one weekly run can be active at once. The `ufc_ingestion` pool has one slot shared by the manual and weekly ingestion tasks. CLI commands run outside that pool. Weekly tasks retry twice at five-minute intervals. To investigate a failure, open the run in Airflow, select the failed task and read its logs. After resolving the issue, clear the failed task and its downstream tasks to resume. Each successful page remains saved.

If a run was missed, check the run list first. When no run is active or queued and the latest Monday hasn't been processed, trigger one refresh.

```sh
docker compose exec airflow-scheduler airflow dags trigger ufc_weekly_pipeline
```

Airflow uses an isolated dbt virtual environment, a read-only project mount and temporary build directories. Task output is retained in Airflow logs. The standalone dbt commands below use the same dependency versions and keep their own artifacts. After changing `dbt/requirements.txt`, rebuild both images and restart Airflow when it is idle.

```sh
docker compose build airflow-scheduler dbt
docker compose up -d
```

## Backfill bout IDs

Run a five-event smoke check, then trigger the DAG to process the remaining historical events:

```sh
docker compose run --rm airflow-scheduler bash -lc 'xvfb-run -a python -m ufc_ingest.cli backfill-bouts --limit 5'
docker compose exec airflow-scheduler airflow dags trigger ufc_bout_backfill
```

The bout job selects events dated before today in America/Edmonton with no successful event detail fetch. It uses one browser tab and commits one event page at a time. On failure, rerun the DAG: previously committed pages are skipped. Inspect progress with:

```sh
docker compose exec postgres psql -U ufc -d ufc -c 'SELECT count(*) FROM raw.event_detail_fetch; SELECT count(*) FROM raw.bout;'
```

## Backfill bout summaries from saved HTML

Run a five-page smoke check, then trigger the full manual Airflow DAG:

```sh
docker compose run --rm --no-deps airflow-scheduler bash -lc 'python -m ufc_ingest.cli backfill-bout-summary --limit 5'
docker compose exec airflow-scheduler airflow dags trigger ufc_bout_summary_backfill
```

This job reads `raw.event_detail_fetch.html` from Postgres; it makes no requests to UFCStats. It inserts one `raw.bout_summary` row per registered fight, with fighter IDs and names, outcome, division, method, finish, title-fight flag, and each fighter's KD/STR/TD/SUB summary figures. Incomplete source rows are retained with null fields, `parse_status = 'partial'`, and reasons in `parse_issues`. A normal rerun skips rows already parsed from their current fetch. To reparse after changing the parser, run the CLI with `--force`.

Inspect coverage and incomplete rows:

```sh
docker compose exec postgres psql -U ufc -d ufc -c "SELECT count(*) AS bouts FROM raw.bout; SELECT parse_status, count(*) FROM raw.bout_summary GROUP BY parse_status; SELECT fight_id, parse_issues FROM raw.bout_summary WHERE parse_status = 'partial' LIMIT 20;"
```

## Backfill detailed fight statistics

The fight-details page has fight totals and per-round tables for both fighters. Run a five-fight smoke check, then trigger the manual Airflow DAG for the remaining historical fights:

```sh
docker compose run --rm --no-deps airflow-scheduler bash -lc 'xvfb-run -a python -m ufc_ingest.cli backfill-fight-details --limit 5'
docker compose exec airflow-scheduler airflow dags trigger ufc_fight_detail_backfill
```

Each successful fight stores its source HTML in `raw.bout_detail_fetch`, two rows in `raw.bout_fighter_totals`, and two rows per round in `raw.bout_fighter_round_stats`. Counts such as strikes and takedowns are stored as landed and attempted integers; percentages can be calculated later. `--` source values become null. When UFCStats explicitly says round-by-round statistics are unavailable, the collector saves that page in `raw.bout_detail_unavailable` and skips it on normal reruns. Other failed pages remain pending for a retry. Use `backfill-fight-details --retry-unavailable` to recheck unavailable pages after the source changes. The collector waits at least two seconds between pages, restarts its browser periodically, and commits one fight at a time. The full historical run contains thousands of pages and can take several hours.

Inspect coverage:

```sh
docker compose exec postgres psql -U ufc -d ufc -c 'SELECT count(*) FROM raw.bout_detail_fetch; SELECT count(*) FROM raw.bout_detail_unavailable; SELECT count(*) FROM raw.bout_fighter_totals; SELECT count(*) FROM raw.bout_fighter_round_stats;'
```

`raw.bout_summary` remains the event-page summary and source cross-check while detailed coverage grows. Fighter order on fight pages can differ from event-page order; use fighter IDs to join records.

## Backfill fighter profiles

The collector combines both fighter ID columns from bout summaries, fighter totals, and valid UFCStats fighter links in registered bouts from saved event HTML. It selects distinct IDs in sorted order. A missing name on an event link does not disqualify a valid ID.

Run a five-profile check without starting an Airflow run. Each successful profile is committed to the local `ufc` database.

```sh
docker compose run --rm --no-deps airflow-scheduler bash -lc 'xvfb-run -a python -m ufc_ingest.cli backfill-fighter-profiles --limit 5'
docker compose exec postgres psql -U ufc -d ufc -c 'SELECT parse_status, count(*) FROM raw.fighter_profile GROUP BY parse_status;'
```

When ready, start the full manual backfill.

```sh
docker compose exec airflow-scheduler airflow dags trigger ufc_fighter_profile_backfill
```

The manual fighter DAG skips saved profiles, including partial profiles. Failed pages remain pending. Weekly runs use `--refresh-active` to also refresh fighters with a completed event on or after the Edmonton date of their last update. Events dated today or later do not trigger a refresh. Use `--force` instead to include all existing profiles. The collector reuses an identical HTML snapshot and updates the current profile in the same transaction.

UFCStats career figures reflect the profile at collection time and can differ from statistics calculated from recorded UFC bouts. Percentages use a 0–100 scale. Missing values are null, and a record without an explicit no-contest count leaves that field null. The full page includes fight history for future parsing.

## Build the dbt staging views

With Postgres running and the ingestion migrations applied, run these commands from the repo root. The dbt container connects to `postgres:5432/ufc` using the existing Compose credentials. Its commands run independently of Airflow, so a backfill can continue while you build.

```sh
docker compose build dbt
make dbt-debug
make dbt-build
```

Use `make dbt-run` to update views without tests, or `make dbt-test` to check the existing views. `make dbt-docs` generates the catalog and serves the model descriptions and lineage at <http://localhost:8081>. Press Ctrl+C in that terminal to stop serving docs.

| View in `staging` | One row represents |
| --- | --- |
| `stg_ufc__events` | A registered event, possibly future-dated |
| `stg_ufc__bouts` | A registered fight |
| `stg_ufc__bout_summary` | An event-page fight summary, including partial records |
| `stg_ufc__fighter_profiles` | A fighter's current profile |
| `stg_ufc__fighter_totals` | One fighter in one detailed fight |
| `stg_ufc__fighter_round_stats` | One fighter in one round |
| `stg_ufc__bout_detail_unavailable` | A fight whose page explicitly reports unavailable round stats |

Each view reads the latest committed data. Refresh your query in the database viewer to see new records. Staging trims text, maps blank values and missing markers to null, preserves numeric zeros and parsing metadata, and excludes HTML.

```sql
select parse_status, count(*) as fighters
from staging.stg_ufc__fighter_profiles
group by parse_status;
```

The build fails on key, relationship, metric, or row count errors. Four checks report warnings for partial profiles, partial summaries, fighter IDs in the structured bout data that lack profiles, and past bouts awaiting detailed stats. Explicitly unavailable fights are excluded from the pending count. Compare each view with its source in a single query so concurrent inserts cannot change the counts between reads.

The empty `silver/` and `gold/` model folders are reserved for `silver_*` views and `gold_*` tables. dbt reports these two configuration paths as unused until their first models are added. Only the `staging` schema is built in this chunk.

## Verify ingestion

The browser access check runs inside the target container and does not write to Postgres:

```sh
docker compose run --rm --no-deps airflow-scheduler bash -lc 'xvfb-run -a python -m ufc_ingest.cli check-access'
```

Create a disposable test database once after the initial setup, then run the full test suite inside the container:

```sh
docker compose exec postgres createdb -U ufc -T ufc ufc_test
docker compose run --rm --no-deps -v "$PWD/tests:/opt/airflow/tests:ro" airflow-scheduler bash -lc 'TEST_DATABASE_URL="${UFC_DATABASE_URL}_test" pytest -q /opt/airflow/tests'
```

The integration tests truncate only databases whose names end in `_test`, create fixture events, and check idempotence and rollback. Run `createdb` when the main `ufc` database is idle; PostgreSQL cannot clone a database with active connections. If `ufc_test` already exists, skip that command.

If `ufc_test` already existed before these migrations, apply them to it once with `docker compose run --rm --no-deps ufc-db-migrate psql -h postgres -U ufc -d ufc_test -v ON_ERROR_STOP=1 -f /migrations/002_event_bouts.sql -f /migrations/003_bout_summary.sql -f /migrations/004_bout_details.sql -f /migrations/005_rename_bout_summary.sql -f /migrations/006_bout_detail_unavailable.sql -f /migrations/007_fighter_profiles.sql`.

## Data

- `raw.source_page`: exact fetched HTML, source URL, fetch time, SHA-256 digest, and parsed event count.
- `raw.event`: source event ID, detail URL, name, date, location, and first/last-seen times.
- `raw.event_detail_fetch`: source HTML and provenance for one successfully parsed event page.
- `raw.bout`: source bout ID, event ID, detail URL, order on the event page, and first/last-seen times.
- `raw.bout_summary`: one event-page summary per bout, including both fighters, outcome, method, finish, headline figures, source fetch, and parsing status.
- `raw.bout_detail_fetch`: exact fetched fight-page HTML, source URL, fetch time, SHA-256 digest, and round count.
- `raw.bout_detail_unavailable`: source HTML and check time for fight pages that explicitly say round statistics are unavailable.
- `raw.bout_fighter_totals`: one row per fighter per fight, with totals and striking breakdowns.
- `raw.bout_fighter_round_stats`: one row per fighter per round, with the same detailed metrics.
- `raw.fighter_detail_fetch` stores distinct HTML snapshots per fighter with the source URL, timestamp and SHA-256 digest.
- `raw.fighter_profile` stores each fighter's current record, physical attributes, career metrics, parsing issues and source snapshot ID.

The collector uses a visible Chromium process under a virtual display in Docker. If the site returns a challenge or incomplete page, it exits with an error and leaves existing event rows intact. Source access and reuse are governed by the source site's terms.

`raw.event` mirrors the source index. Do not infer that every listed event has already occurred: the index can contain a future-dated event. Later curated models should use event date and bout results to decide whether an event is completed.
