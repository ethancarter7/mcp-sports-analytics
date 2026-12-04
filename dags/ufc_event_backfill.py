"""Manually triggered first-stage UFC event index backfill."""

import subprocess

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="ufc_event_backfill",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=False,
    tags=["ufc", "backfill"],
)
def ufc_event_backfill():
    @task(retries=1)
    def collect_events():
        subprocess.run(
            ["xvfb-run", "-a", "python", "-m", "ufc_ingest.cli", "backfill-events"],
            check=True,
        )

    collect_events()


ufc_event_backfill()
