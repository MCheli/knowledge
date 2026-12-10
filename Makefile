# One-command setup and the everyday checks. Python runs through uv (backend/uv.lock, Python
# 3.11.18 from backend/.python-version); the frontend through pnpm (frontend/pnpm-lock.yaml,
# Node from frontend/.nvmrc).
.PHONY: setup test test-backend test-frontend lint e2e build dev dev-backend dev-frontend docker

E2E_PYTHON ?= $(CURDIR)/backend/.venv/bin/python

setup:
	cd backend && uv sync --frozen
	cd frontend && pnpm install --frozen-lockfile

test: lint test-backend test-frontend

lint:
	cd backend && uv run --frozen python app/vendor/mcp_oauth/check_vendored.py --version 0.1.1
	cd backend && uv run --frozen ruff check . && uv run --frozen black --check .
	cd frontend && pnpm lint && pnpm format:check

test-backend:
	cd backend && uv run --frozen pytest

test-frontend:
	cd frontend && pnpm test

build:
	cd frontend && pnpm build && pnpm build:check

# Phone-width Playwright checks against the built frontend served by the backend. Needs the
# browsers once: cd frontend && pnpm exec playwright install webkit chromium
e2e: build
	cd frontend && E2E_PYTHON=$(E2E_PYTHON) pnpm test:e2e

# Backend on :8000 and the Vite dev server on :5173 (proxies /api to the backend).
dev:
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend:
	cd backend && uv run --frozen uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && pnpm dev

docker:
	docker build -t knowledge .
