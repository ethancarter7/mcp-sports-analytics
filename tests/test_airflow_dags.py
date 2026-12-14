"""Check actual Airflow task dependencies and the Edmonton schedule without running jobs."""

from datetime import timedelta
from pathlib import Path

import pendulum
import pytest

pytest.importorskip("airflow")
from airflow.dag_processing.dagbag import DagBag
from airflow.timetables.base import DataInterval, TimeRestriction


@pytest.fixture(scope="module")
def dags():
    folder = Path(__file__).resolve().parents[1] / "dags"
    bag = DagBag(dag_folder=folder, known_pools={"default_pool", "ufc_ingestion"})
    assert not bag.import_errors, bag.import_errors
    return bag.dags


def test_weekly_pipeline_orders_shared_tasks_and_keeps_manual_ids(dags):
    weekly = dags["ufc_weekly_pipeline"]
    assert not weekly.catchup and weekly.max_active_runs == 1
    manual_tasks = {
        "ufc_event_backfill": "collect_events",
        "ufc_bout_backfill": "collect_bout_ids",
        "ufc_bout_summary_backfill": "parse_bout_summaries",
        "ufc_fight_detail_backfill": "collect_fight_details",
        "ufc_fighter_profile_backfill": "collect_fighter_profiles",
    }
    previous = set()
    for name, task_id in manual_tasks.items():
        manual = dags[name]
        assert not manual.timetable.can_be_scheduled
        assert list(manual.task_ids) == [task_id]
        step = weekly.get_task(task_id)
        assert step.pool == manual.get_task(task_id).pool == "ufc_ingestion"
        assert step.upstream_task_ids == previous
        previous = {task_id}
    assert weekly.get_task("dbt_build").upstream_task_ids == previous
    assert weekly.get_task("collect_fighter_profiles").op_kwargs["refresh_active"] is True
    assert not dags["ufc_fighter_profile_backfill"].tasks[0].op_kwargs.get("refresh_active", False)
    for step in weekly.tasks:
        assert step.execution_timeout is not None
        assert step.retries == 2 and step.retry_delay == timedelta(minutes=5)


@pytest.mark.parametrize("year,month,day,utc_hour", [
    (2025, 3, 3, 18), (2025, 10, 27, 19),  # Historical spring and fall transitions.
    (2026, 12, 7, 18), (2027, 3, 8, 18), (2027, 11, 1, 18),  # Permanent Alberta time.
])
def test_monday_noon_in_edmonton(dags, year, month, day, utc_hour):
    zone = "America/Edmonton"
    before = pendulum.datetime(year, month, day, 12, tz=zone)
    info = dags["ufc_weekly_pipeline"].timetable.next_dagrun_info(
        last_automated_data_interval=DataInterval.exact(before.in_timezone("UTC")),
        restriction=TimeRestriction(earliest=None, latest=None, catchup=True),
    )
    assert info.run_after.in_timezone(zone) == before.add(weeks=1)
    assert info.run_after.in_timezone("UTC").hour == utc_hour
