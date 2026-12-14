from datetime import timedelta

from airflow.sdk import task

from tasks import run_ingestion


@task(pool="ufc_ingestion", execution_timeout=timedelta(hours=12))
def collect_fighter_profiles(refresh_active: bool = False):
    options = ["--refresh-active"] if refresh_active else []
    run_ingestion("backfill-fighter-profiles", *options)
