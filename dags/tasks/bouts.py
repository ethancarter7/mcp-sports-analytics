from datetime import timedelta

from airflow.sdk import task

from tasks import run_ingestion


@task(pool="ufc_ingestion", execution_timeout=timedelta(hours=6))
def collect_bout_ids():
    run_ingestion("backfill-bouts")


@task(pool="ufc_ingestion", execution_timeout=timedelta(hours=1))
def parse_bout_summaries():
    run_ingestion("backfill-bout-summary", browser=False)


@task(pool="ufc_ingestion", execution_timeout=timedelta(hours=48))
def collect_fight_details():
    run_ingestion("backfill-fight-details")
