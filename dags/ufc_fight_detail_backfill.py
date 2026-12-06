"""Manually collect detailed fight and round statistics."""

import subprocess

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="ufc_fight_detail_backfill",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=False,
    max_active_runs=1,
    tags=["ufc", "backfill"],
)
def ufc_fight_detail_backfill():
    @task(retries=1)
    def collect_fight_details():
        subprocess.run(
            ["xvfb-run", "-a", "python", "-m", "ufc_ingest.cli", "backfill-fight-details"],
            check=True,
        )

    collect_fight_details()


ufc_fight_detail_backfill()
