"""Build the mounted dbt project in an isolated environment per task attempt."""

from datetime import timedelta
import os
import subprocess
from tempfile import TemporaryDirectory

from airflow.sdk import task


@task(execution_timeout=timedelta(minutes=30))
def dbt_build():
    with TemporaryDirectory(prefix="ufc-dbt-") as work:
        subprocess.run(
            ["/opt/airflow/dbt-venv/bin/dbt", "build"],
            cwd="/opt/airflow/dbt",
            env={
                **os.environ,
                "DBT_TARGET_PATH": f"{work}/target",
                "DBT_LOG_PATH": f"{work}/logs",
            },
            check=True,
        )
