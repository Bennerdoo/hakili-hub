.PHONY: up down seed reset test

up:
	docker compose up --build

down:
	docker compose down

seed:
	docker compose exec backend python -m app.core.seed

reset:
	docker compose exec backend python -m app.core.seed --reset

test:
	docker compose exec backend pytest -v
