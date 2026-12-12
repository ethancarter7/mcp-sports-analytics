"""Manually collect current UFCStats profiles for registered fighters."""

import subprocess

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="ufc_fighter_profile_backfill",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=False,
    max_active_runs=1,
    tags=["ufc", "backfill"],
)
def ufc_fighter_profile_backfill():
    @task(retries=1)
    def collect_fighter_profiles():
        subprocess.run(
            ["xvfb-run", "-a", "python", "-m", "ufc_ingest.cli", "backfill-fighter-profiles"],
            check=True,
        )

    collect_fighter_profiles()


ufc_fighter_profile_backfill()
