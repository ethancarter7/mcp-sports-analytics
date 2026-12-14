FROM apache/airflow:3.4.0-python3.11

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium xvfb xauth \
    && rm -rf /var/lib/apt/lists/*

USER airflow
COPY requirements.txt /tmp/ufc-requirements.txt
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /tmp/ufc-requirements.txt

# Keep dbt's Python dependencies separate from Airflow's pinned packages.
COPY dbt/requirements.txt /tmp/dbt-requirements.txt
RUN python -m venv /opt/airflow/dbt-venv \
    && /opt/airflow/dbt-venv/bin/python -m pip install --no-cache-dir -r /tmp/dbt-requirements.txt
