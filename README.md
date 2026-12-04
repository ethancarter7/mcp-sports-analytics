# UFC analytics ingestion — chunks 1–2

The first slice discovers completed UFCStats events. The second reads their event detail pages and stores bout IDs and links. Both use manual Airflow DAGs; fighter profiles, bout results, round stats, dbt, and MCP follow later.

## Run locally

1. Copy `.env.example` to `.env`, replace `AIRFLOW_JWT_SECRET` with a random string of at least 64 characters, and set a local Postgres password if desired.
2. Run `make airflow` to start the stack and open the Airflow UI on macOS. Use `make password` to print the current login, `make status` to check containers, `make logs` to follow Airflow logs, and `make down` to stop the stack.
3. Trigger the event registry with `docker compose exec airflow-scheduler airflow dags trigger ufc_event_backfill`. Then run a five-event bout smoke check and trigger the full bout DAG as shown below. The Airflow UI is available at <http://localhost:8080>.
4. Inspect the result with `docker compose exec postgres psql -U ufc -d ufc -c 'SELECT count(*) FROM raw.event;'`.

The first Docker run creates two databases in one Postgres service: `airflow` for Airflow metadata and `ufc` for source data. The event DAG has no schedule yet. It fetches the completed-events index once, validates all rows, and writes a source page snapshot plus event upserts in one transaction. A repeated run updates `last_seen_at` without duplicating events. A run with fewer than 100 parsed events, or fewer than the existing registry, fails without changing event rows.

The `ufc-db-migrate` Compose service applies the bout schema to the existing `ufc` database on startup. Its SQL is idempotent, so restarting the stack preserves event and bout rows.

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

## Data

- `raw.source_page`: exact fetched HTML, source URL, fetch time, SHA-256 digest, and parsed event count.
- `raw.event`: source event ID, detail URL, name, date, location, and first/last-seen times.
- `raw.event_detail_fetch`: source HTML and provenance for one successfully parsed event page.
- `raw.bout`: source bout ID, event ID, detail URL, order on the event page, and first/last-seen times.

The collector uses a visible Chromium process under a virtual display in Docker. If the site returns a challenge or incomplete page, it exits with an error and leaves existing event rows intact. Source access and reuse are governed by the source site's terms.

`raw.event` mirrors the source index. Do not infer that every listed event has already occurred: the index can contain a future-dated event. Later curated models should use event date and bout results to decide whether an event is completed.
