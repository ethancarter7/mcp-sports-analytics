"""Refresh UFC data and build dbt every Monday at noon in Edmonton."""

from datetime import timedelta

import pendulum
from airflow.sdk import dag
from airflow.timetables.trigger import CronTriggerTimetable

from tasks.bouts import collect_bout_ids, collect_fight_details, parse_bout_summaries
from tasks.dbt import dbt_build
from tasks.events import collect_events
from tasks.fighters import collect_fighter_profiles


ZONE = "America/Edmonton"


@dag(
    dag_id="ufc_weekly_pipeline",
    schedule=CronTriggerTimetable("0 12 * * 1", timezone=ZONE),
    start_date=pendulum.datetime(2026, 12, 14, 12, tz=ZONE),
    catchup=False,
    is_paused_upon_creation=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["ufc", "weekly"],
)
def ufc_weekly_pipeline():
    (
        collect_events()
        >> collect_bout_ids()
        >> parse_bout_summaries()
        >> collect_fight_details()
        >> collect_fighter_profiles(refresh_active=True)
        >> dbt_build()
    )


ufc_weekly_pipeline()
