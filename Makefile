.PHONY: install dev api web test lint typecheck build compose-up compose-down migrate seed verify

install:
	npm ci
	python -m pip install -e "apps/api[dev]"

dev:
	docker compose up --build

api:
	cd apps/api && python -m uvicorn app.main:app --reload --port 8000

web:
	npm run dev

test:
	python -m pytest apps/api/tests
	npm run test

lint:
	python -m ruff format --check apps/api
	python -m ruff check apps/api
	npm run lint

typecheck:
	python -m mypy --config-file apps/api/pyproject.toml apps/api/app
	npm run typecheck

build:
	npm run build

compose-up:
	docker compose up -d --build

compose-down:
	docker compose down

migrate:
	cd apps/api && python -m alembic upgrade head

seed:
	cd apps/api && python -m app.cli seed-demo

verify: lint typecheck test build
