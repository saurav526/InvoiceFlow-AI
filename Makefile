.PHONY: up down logs test lint typecheck generate eval seed demo

up:
	docker compose up -d --build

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
	cd backend && python scripts/evaluate_pipeline.py --offline --min-accuracy 92.0

seed:
	cd backend && python scripts/seed.py

demo: up
	@echo "InvoiceFlow AI running at http://localhost:5173 (or :3000) — Demo: admin@invoiceflow.in / admin123"
