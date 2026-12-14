from datetime import timedelta

from airflow.sdk import task

from tasks import run_ingestion


@task(pool="ufc_ingestion", execution_timeout=timedelta(minutes=10))
def collect_events():
    run_ingestion("backfill-events")
