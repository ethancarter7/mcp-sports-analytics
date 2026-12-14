"""Manually collect current UFCStats profiles for registered fighters."""

import pendulum
from airflow.sdk import dag

from tasks.fighters import collect_fighter_profiles


@dag(
    dag_id="ufc_fighter_profile_backfill",
    schedule=None,
    default_args={"retries": 1},
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=False,
    max_active_runs=1,
    tags=["ufc", "backfill"],
)
def ufc_fighter_profile_backfill():
    collect_fighter_profiles()


ufc_fighter_profile_backfill()
