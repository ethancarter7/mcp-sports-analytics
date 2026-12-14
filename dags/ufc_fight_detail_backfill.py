"""Manually collect detailed fight and round statistics."""

import pendulum
from airflow.sdk import dag

from tasks.bouts import collect_fight_details


@dag(
    dag_id="ufc_fight_detail_backfill",
    schedule=None,
    default_args={"retries": 1},
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=False,
    max_active_runs=1,
    tags=["ufc", "backfill"],
)
def ufc_fight_detail_backfill():
    collect_fight_details()


ufc_fight_detail_backfill()
