"""Manually triggered first-stage UFC event index backfill."""

import pendulum
from airflow.sdk import dag

from tasks.events import collect_events


@dag(
    dag_id="ufc_event_backfill",
    schedule=None,
    default_args={"retries": 1},
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=False,
    tags=["ufc", "backfill"],
)
def ufc_event_backfill():
    collect_events()


ufc_event_backfill()
