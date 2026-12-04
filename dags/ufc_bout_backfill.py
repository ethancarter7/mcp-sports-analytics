"""Manually triggered event-to-bout ID backfill."""

import subprocess

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="ufc_bout_backfill",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=False,
    max_active_runs=1,
    tags=["ufc", "backfill"],
)
def ufc_bout_backfill():
    @task(retries=1)
    def collect_bout_ids():
        subprocess.run(
            ["xvfb-run", "-a", "python", "-m", "ufc_ingest.cli", "backfill-bouts"],
            check=True,
        )

    collect_bout_ids()


ufc_bout_backfill()
