.PHONY: run test seed evaluate evaluate-heldout evaluate-heldout-v2 lock lint frontend-install frontend-build demo

COMPOSE ?= docker compose

ifeq ($(shell uv --version >/dev/null 2>&1 && echo yes),yes)
PY_RUN := uv run python -m
else
PY_RUN := PYTHONPATH=src:.venv/lib/python3.12/site-packages /opt/homebrew/bin/python3.12 -m
endif

run:
	@if command -v docker >/dev/null 2>&1; then \
		$(COMPOSE) up --build; \
	else \
		echo "Docker not available — seeding SQLite demo then serving API on :8000"; \
		$(PY_RUN) voice_safety.cli generate-data; \
		$(PY_RUN) voice_safety.cli seed; \
		$(PY_RUN) uvicorn voice_safety.main:app --host 0.0.0.0 --port 8000; \
	fi

up:
	$(COMPOSE) up --build

down:
	$(COMPOSE) down -v

test:
	$(PY_RUN) pytest -q

test-invariants:
	$(PY_RUN) pytest -q tests/invariants

seed:
	$(PY_RUN) voice_safety.cli seed

evaluate:
	$(PY_RUN) voice_safety.cli evaluate

evaluate-heldout:
	$(PY_RUN) voice_safety.cli evaluate-heldout

evaluate-heldout-v2:
	$(PY_RUN) voice_safety.cli evaluate-heldout-v2

lock:
	uv lock

frontend-install:
	cd frontend && npm install

frontend-build:
	cd frontend && npm run build

demo:
	$(PY_RUN) voice_safety.cli demo
