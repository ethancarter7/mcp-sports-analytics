"""Manually parse stored event pages into bout summaries."""

import subprocess

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="ufc_bout_summary_backfill",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=False,
    max_active_runs=1,
    tags=["ufc", "backfill"],
)
def ufc_bout_summary_backfill():
    @task(retries=1)
    def parse_bout_summaries():
        subprocess.run(
            ["python", "-m", "ufc_ingest.cli", "backfill-bout-summary"],
            check=True,
        )

    parse_bout_summaries()


ufc_bout_summary_backfill()
