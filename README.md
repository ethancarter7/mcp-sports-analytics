# UFC analytics ingestion — chunks 1–4

The first slice discovers UFCStats events. The second stores bout IDs from event pages. The third parses those saved pages into fight summaries. The fourth reads individual fight pages for fighter totals and round-by-round statistics. All four use manual Airflow DAGs; fighter profiles, dbt, and MCP follow later.

## Run locally

1. Copy `.env.example` to `.env`, replace `AIRFLOW_JWT_SECRET` with a random string of at least 64 characters, and set a local Postgres password if desired.
2. Run `make airflow` to start the stack and open the Airflow UI on macOS. Use `make password` to print the current login, `make status` to check containers, `make logs` to follow Airflow logs, and `make down` to stop the stack.
3. Trigger the event registry with `docker compose exec airflow-scheduler airflow dags trigger ufc_event_backfill`. Then run a five-event bout smoke check and trigger the full bout DAG as shown below. The Airflow UI is available at <http://localhost:8080>.
4. Inspect the result with `docker compose exec postgres psql -U ufc -d ufc -c 'SELECT count(*) FROM raw.event;'`.

The first Docker run creates two databases in one Postgres service: `airflow` for Airflow metadata and `ufc` for source data. The event DAG has no schedule yet. It fetches the completed-events index once, validates all rows, and writes a source page snapshot plus event upserts in one transaction. A repeated run updates `last_seen_at` without duplicating events. A run with fewer than 100 parsed events, or fewer than the existing registry, fails without changing event rows.

The `ufc-db-migrate` Compose service applies the ingestion schemas to the existing `ufc` database on startup. Its SQL is idempotent, so restarting the stack preserves existing rows.

To connect from a desktop database viewer, choose PostgreSQL and use host `localhost`, port `5433`, database `ufc`, user `ufc`, and the `POSTGRES_PASSWORD` value from `.env` (or `local_dev_only` if unchanged). Disable SSL for this local connection. The port is bound only to your computer's loopback interface.

The Python ingestion package is grouped by source entity: `src/ufc_ingest/events/` holds event index collection, parsing, and storage; `src/ufc_ingest/bouts/` holds event detail collection, bout-link parsing, and storage. `src/ufc_ingest/cli.py` is the shared entry point used by the Airflow DAGs.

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

## Verify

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

If `ufc_test` already existed before these migrations, apply them to it once with `docker compose run --rm --no-deps ufc-db-migrate psql -h postgres -U ufc -d ufc_test -v ON_ERROR_STOP=1 -f /migrations/002_event_bouts.sql -f /migrations/003_bout_summary.sql -f /migrations/004_bout_details.sql -f /migrations/005_rename_bout_summary.sql -f /migrations/006_bout_detail_unavailable.sql`.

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

The collector uses a visible Chromium process under a virtual display in Docker. If the site returns a challenge or incomplete page, it exits with an error and leaves existing event rows intact. Source access and reuse are governed by the source site's terms.

`raw.event` mirrors the source index. Do not infer that every listed event has already occurred: the index can contain a future-dated event. Later curated models should use event date and bout results to decide whether an event is completed.
