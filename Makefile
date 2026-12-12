.PHONY: up down logs test lint typecheck generate eval seed

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f

test:
	cd backend && pytest -v

lint:
	cd backend && ruff check app tests scripts

typecheck:
	cd backend && mypy app

generate:
	cd backend && python scripts/generate_synthetic_invoices.py

eval:
	cd backend && python scripts/evaluate_pipeline.py --offline

seed:
	cd backend && python scripts/seed.py
