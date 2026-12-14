"""Manually triggered event-to-bout ID backfill."""

import pendulum
from airflow.sdk import dag

from tasks.bouts import collect_bout_ids


@dag(
    dag_id="ufc_bout_backfill",
    schedule=None,
    default_args={"retries": 1},
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=False,
    max_active_runs=1,
    tags=["ufc", "backfill"],
)
def ufc_bout_backfill():
    collect_bout_ids()


ufc_bout_backfill()
