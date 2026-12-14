"""Manually parse stored event pages into bout summaries."""

import pendulum
from airflow.sdk import dag

from tasks.bouts import parse_bout_summaries


@dag(
    dag_id="ufc_bout_summary_backfill",
    schedule=None,
    default_args={"retries": 1},
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    is_paused_upon_creation=False,
    max_active_runs=1,
    tags=["ufc", "backfill"],
)
def ufc_bout_summary_backfill():
    parse_bout_summaries()


ufc_bout_summary_backfill()
