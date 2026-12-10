.PHONY: up down logs migrations migrate seed bootstrap test test-backend test-agent test-frontend lint i18n ope shell lock lock-check

COMPOSE := docker compose
MANAGE := $(COMPOSE) exec backend python manage.py

up:            ## Start the whole stack
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f backend worker frontend

migrations:    ## Generate migrations (first run on a fresh checkout)
	$(MANAGE) makemigrations accounts points notifications forum messaging events mentorship shop agent volunteers contact jobs language newsletter career cms

migrate:
	$(MANAGE) migrate

seed:          ## Demo content: knowledge base, CMS pages, forum, events, shop, mentors
	$(MANAGE) seed

bootstrap: up migrations migrate seed  ## One-shot local setup
	@echo "Site: http://localhost:3000  ·  API docs: http://localhost:8000/api/docs/  ·  CMS: http://localhost:8000/cms/  ·  Mail: http://localhost:8025"

test: test-backend test-frontend

test-backend:  ## Django + agent tests against PostgreSQL
	# The container runs with the dev settings; tests need their own (local cache, eager Celery, in-memory mail)
	$(COMPOSE) exec -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest

test-agent:    ## Agent runtime only — no database or network needed
	cd backend && python -m pytest agent_runtime -q

test-frontend:
	cd frontend && npm test && npm run check:i18n

lint:
	cd backend && ruff check . && ruff format --check .
	cd frontend && npm run lint && npm run typecheck

i18n:
	cd frontend && npm run check:i18n

ope:           ## Off-policy evaluation of candidate strategy policies
	$(MANAGE) agent_ope_report

shell:
	$(MANAGE) shell

# Backend dependencies are pinned with hashes. Edit pyproject.toml (or requirements/agent.in), then run
# `make lock`; uv keeps every existing pin it can, so only what changed moves.
LOCK := uv pip compile --universal --python-version 3.12 --generate-hashes -q

lock:          ## Re-resolve backend dependencies into requirements/*.lock
	cd backend && $(LOCK) pyproject.toml -o requirements/base.lock \
		&& $(LOCK) pyproject.toml --extra dev -o requirements/dev.lock \
		&& $(LOCK) requirements/agent.in -c requirements/dev.lock -o requirements/agent.lock

lock-check:    ## Fail when pyproject.toml changed without `make lock`
	$(MAKE) lock && git diff --exit-code -- backend/requirements
