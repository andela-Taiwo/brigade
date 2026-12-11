.PHONY: help setup lint fmt typecheck test check migrate seed api web web-setup web-check dev

help: ## list targets
	@grep -E '^[a-z-]+:.*## ' Makefile | awk -F ':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

setup: ## install locked Python dependencies
	uv sync --frozen

lint: ## lint and check formatting
	uv run --frozen ruff check .
	uv run --frozen ruff format --check .

fmt: ## format the code
	uv run --frozen ruff format .
	uv run --frozen ruff check --fix .

typecheck: ## strict type check
	uv run --frozen mypy

test: ## run the backend tests
	uv run --frozen pytest

migrate: ## create or upgrade the database
	uv run --frozen alembic upgrade head

seed: migrate ## load the toy country and demo users (needs SEED_PASSWORD)
	uv run --frozen python -m brigade.seed

api: ## run the API on http://localhost:8000
	uv run --frozen uvicorn brigade.api.app:app_from_env --factory --reload --port 8000

web-setup: ## install locked frontend dependencies
	cd web && npm ci

web: ## run the frontend on http://localhost:5173
	cd web && npm run dev

web-check: ## type check, lint and test the frontend
	cd web && npm run check

dev: ## run the API and the frontend together
	$(MAKE) -j2 api web

check: lint typecheck test web-check ## everything
