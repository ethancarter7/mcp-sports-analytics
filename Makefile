.PHONY: help up airflow password status logs down

help:
	@echo "make airflow  Start the stack and open the Airflow UI"
	@echo "make password Show the current Airflow login"
	@echo "make up       Start the stack"
	@echo "make status   Show container status"
	@echo "make logs     Follow Airflow logs"
	@echo "make down     Stop the stack"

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
