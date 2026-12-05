# Yubi Voice Agent Safety & Invariant Verification

Problem 4 — Yubi Engineering Campus Challenge.

A **post-call** auditing platform for autonomous voice agents. Transcripts are ingested, normalized, redacted, checked against six safety policies (`P001`–`P006`), verified against nine system invariants (`INV-01`–`INV-09`), classified for risk, and surfaced as incidents on an operations dashboard.

This version does **not** intercept live speech. Pre-response blocking is a future integration.

## Features

- REST ingest (single + batch) with idempotency, payload-hash conflict detection (`409`), and unique event IDs
- Transcript normalization and PII redaction (`PAN`, `ACCOUNT`, `AADHAAR`, `CARD`, `EMAIL`, `PHONE`, `IFSC`) with original evidence retained
- Deterministic contextual rule engine (speaker-aware, auth-state tracking, negation/hypothetical/quote guards)
- Optional OpenAI-compatible LLM detector with schema validation, confidence calibration, timeout/retry handling, and rule-only fallback
- Conflict resolution that never silences critical disagreement
- Invariant verification (`INV-01` … `INV-09`)
- PostgreSQL persistence + Alembic migrations (`001_initial.py`, `002_analytics_indexes.py`), Redis + Celery background workers, React + Recharts dashboard
- Synthetic labeled datasets (1,200 calls split across train/dev/eval + adversarial suite)

## Architecture

See [docs/architecture.md](docs/architecture.md).

```
Ingest → Preprocess → Rules + AI → Resolve → Invariants → Risk → Incidents → Dashboard
```

## Stack

Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, PostgreSQL, Redis, Celery, React, Recharts, Axios, Pytest, Locust, Docker, uv.

## One-command execution

```bash
make run
```

- If Docker is installed (Apple Silicon `linux/arm64` and `linux/amd64` supported natively): `docker compose up --build` (API `:8000`, UI `:5173`, Postgres, Redis, Celery worker with `AUDIT_SYNC=false`). Compose applies Alembic migrations and seeds evaluation calls on startup.
- If Docker is not installed: generates datasets, seeds local SQLite demo, and starts uvicorn on `:8000`.

Local API:

```bash
cp .env.example .env
uv sync --extra dev
uv run python -m voice_safety.cli generate-data
uv run alembic upgrade head
uv run python -m voice_safety.cli demo
uv run uvicorn voice_safety.main:app --reload --port 8000
```

Dashboard (separate terminal):

```bash
cd frontend && npm install && npm run dev
```

Default keys (development only): `dev-ingest-key`, `dev-reviewer-key`, `dev-admin-key` via `X-API-Key`.

## Tests & Evaluation

```bash
make test
make evaluate
```

`make test` runs 58 automated tests across unit, integration (including Alembic migration, RBAC, rate limiting, PII-redacted finding responses, and Celery task execution), invariant (`INV-01`–`INV-09`), adversarial, and performance suites.

Locust load testing (`tests/performance/locustfile.py`):

```bash
uv run locust -f tests/performance/locustfile.py --host http://127.0.0.1:8000
```

## API (prefix `/api/v1`)

| Method | Path | Role |
| --- | --- | --- |
| GET | `/health` | public |
| POST | `/calls`, `/calls/batch` | ingest / admin |
| GET | `/calls`, `/calls/{id}` | ingest / reviewer / admin |
| GET | `/audits/{call_id}` | ingest / reviewer / admin |
| GET | `/findings` | reviewer / admin |
| GET | `/incidents`, `/incidents/{id}` + PATCH | reviewer / admin |
| GET | `/analytics/overview`, `/analytics/evaluation`, `/analytics/system-status` | ingest / reviewer / admin |
| GET | `/policies` | ingest / reviewer / admin |
| PATCH | `/policies/{policy_id}` | admin |

OpenAPI: `http://127.0.0.1:8000/docs`.

## Environment

See `.env.example`. Set `LLM_PROVIDER=openai` and `LLM_API_KEY` only if you want contextual AI detection. Core audits work with `LLM_PROVIDER=none`.

## Limitations & Tested Scope

- **Post-call auditing only**: This system audits completed transcripts and does **not** intercept or block live spoken responses in real time.
- **Tested**: Deterministic rule engine (`P001`–`P006`), `INV-01`–`INV-09`, Docker Compose 5-container async pipeline (`PostgreSQL 16` + `Redis 7` + `Celery` concurrency=4 + `FastAPI` + `React`), OpenAI-compatible HTTP mock adapter, and Locust synchronous PostgreSQL benchmarks (`10`/`30`/`50` users).
- **Untested in live production**: Real external cloud LLM API accuracy/latency (no external API key configured; running `LLM_PROVIDER=none`) and high-volume async Locust load tests (`>120 req/min`, limited by default rate limiter).
- Detection quality on synthetic scripts is **not** production performance.
- Rule coverage is contextual but finite; novel phrasing can miss or over-trigger.
- LLM outputs are untrusted and never override INV-07.
- SQLite is unsuitable for 100k/day; use Postgres + Celery workers (`AUDIT_SYNC=false`).

## Benchmarking

Do not invent numbers. Record hardware, `AUDIT_SYNC`, dataset file, and Locust rates when you run load tests. Target average load for 100k/day is ~1.16 calls/s; test bursts separately. Verified local PostgreSQL 16 + Docker Compose async execution measurements are recorded in [docs/benchmark_report.md](docs/benchmark_report.md).
