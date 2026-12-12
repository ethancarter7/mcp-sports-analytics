FROM python:3.12-slim

RUN pip install --no-cache-dir dbt-core==1.10.15 dbt-postgres==1.9.1
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /project
ENTRYPOINT ["dbt"]
CMD ["debug"]
