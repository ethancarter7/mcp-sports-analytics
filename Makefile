.PHONY: help up airflow password status logs down
.PHONY: dbt-debug dbt-run dbt-test dbt-build dbt-docs

DBT = docker compose run --rm --no-deps dbt

help:
	@echo "make airflow  Start the stack and open the Airflow UI"
	@echo "make password Show the current Airflow login"
	@echo "make up       Start the stack"
	@echo "make status   Show container status"
	@echo "make logs     Follow Airflow logs"
	@echo "make down     Stop the stack"
	@echo "make dbt-debug Check the dbt project and Postgres connection"
	@echo "make dbt-run   Create or update the dbt models"
	@echo "make dbt-test  Test the existing models"
	@echo "make dbt-build Build and test the models"
	@echo "make dbt-docs  Generate and serve docs at http://localhost:8081"

up:
	docker compose up -d

airflow: up
	open http://localhost:8080

password:
	@docker compose exec -T airflow-api-server python -c 'import json; print("Username: admin"); print("Password:", json.load(open("/opt/airflow/simple_auth_manager_passwords.json.generated"))["admin"])'

status:
	docker compose ps

logs:
	docker compose logs -f airflow-scheduler airflow-dag-processor airflow-api-server

down:
	docker compose down

dbt-debug dbt-run dbt-test dbt-build:
	$(DBT) $(@:dbt-%=%)

dbt-docs:
	$(DBT) docs generate
	docker compose run --rm --no-deps --service-ports dbt docs serve --host 0.0.0.0 --port 8081 --no-browser
