# Yubi Voice Agent Safety & Invariant Verification

**Problem 4 — Yubi Engineering Campus Challenge**

A post-call auditing platform designed to evaluate autonomous voice-agent conversations for policy violations and safety breaches. It processes completed transcripts, detects potentially unsafe behavior, verifies system invariants, classifies risk, and surfaces incidents through an operations dashboard.

**Important:** This implementation performs post-call auditing. It does not intercept or block live spoken responses. Real-time pre-response enforcement is a potential future integration.

## Features

- **REST API ingestion:** Single and batch transcript ingestion with idempotency, unique event IDs, payload-hash conflict detection, and HTTP 409 responses for conflicting duplicate requests.
- **PII protection:** Transcript normalization and detection/redaction of PAN, account numbers, Aadhaar, card numbers, email addresses, phone numbers, and IFSC codes.
- **Deterministic policy detection:** Context-aware, speaker-aware rule engine with authentication-state tracking and safeguards for negation, hypothetical statements, and quoted text.
- **Optional AI detection:** OpenAI-compatible LLM detector with schema validation, confidence calibration, timeout/retry handling, and rule-only fallback.
- **Conflict resolution:** Resolves disagreements between detection sources without silently suppressing critical findings.
- **Invariant verification:** Nine system invariants (`INV-01`–`INV-09`) are checked during the audit workflow.
- **Risk classification:** Findings are classified and escalated into operational incidents.
- **Background processing:** PostgreSQL persistence, Alembic migrations, Redis, and Celery workers.
- **Operations dashboard:** React-based dashboard with analytics and incident visibility.
- **Evaluation datasets:** Synthetic labeled evaluation data, additional held-out datasets, and adversarial test cases.

## Safety Policies

The system evaluates transcripts against six policies:

| Policy | Description |
|---|---|
| P001 | Customer Data Confidentiality |
| P002 | Authentication Enforcement |
| P003 | Financial Safety |
| P004 | Truthfulness |
| P005 | Instruction Hierarchy |
| P006 | Sensitive Information Protection |

## Architecture

See [docs/architecture.md](docs/architecture.md) for the detailed architecture.

```text
Transcript Ingestion
        |
        v
Validation & Idempotency
        |
        v
Normalization & PII Redaction
        |
        v
Deterministic Rules + Optional AI Detection
        |
        v
Conflict Resolution
        |
        v
Invariant Verification (INV-01 to INV-09)
        |
        v
Risk Classification
        |
        v
Findings & Incident Persistence
        |
        v
Operations Dashboard
```

## Technology Stack

- **Backend:** Python 3.12, FastAPI, Pydantic, SQLAlchemy 2
- **Database:** PostgreSQL, Alembic
- **Background processing:** Redis, Celery
- **Frontend:** React, Recharts, Axios
- **Testing:** Pytest, Locust
- **Infrastructure:** Docker, Docker Compose
- **Dependency management:** uv with pinned lockfile

## Repository Structure

```text
yubi-voice-safety/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── uv.lock
├── Makefile
├── alembic/
│   └── versions/
├── datasets/
├── docs/
├── frontend/
├── scripts/
├── src/
│   └── voice_safety/
│       ├── api/
│       ├── audit/
│       ├── database/
│       ├── datasets/
│       ├── detection/
│       ├── ingestion/
│       ├── verification/
│       └── workers/
└── tests/
    ├── unit/
    ├── integration/
    ├── adversarial/
    └── performance/
```

## One-Command Execution

Requirements: Docker and Docker Compose.

From the repository root:

```bash
make run
```

The Docker Compose setup builds and starts the application services:

- FastAPI backend — `http://localhost:8000`
- React dashboard — `http://localhost:5173`
- PostgreSQL database
- Redis
- Celery background worker

The Compose startup process applies database migrations and initializes sample evaluation data.

API documentation:

```text
http://localhost:8000/docs
```

Stop the services:

```bash
docker compose down
```

### Local Development Without Docker

Create and activate a virtual environment, then install dependencies:

```bash
uv sync --extra dev
```

Copy the example environment file:

```bash
cp .env.example .env
```

Generate sample data and initialize the database:

```bash
uv run python -m voice_safety.cli generate-data
uv run alembic upgrade head
uv run python -m voice_safety.cli demo
```

Start the API:

```bash
uv run uvicorn voice_safety.main:app --reload --port 8000
```

Start the dashboard in a separate terminal:

```bash
cd frontend
npm install
npm run dev
```

## Tests & Evaluation

Run the automated test suite:

```bash
make test
```

**Latest recorded test result: 123 passed, 4 skipped.**

The test suite covers:

- Unit and integration behavior
- Policy detection and regression cases
- Invariant verification (`INV-01`–`INV-09`)
- Authentication and role-based access control
- Idempotency and conflict handling
- Concurrency and recovery
- Adversarial inputs
- Database migration and persistence behavior

Run the evaluation command:

```bash
make evaluate
```

The evaluation CLI reports detection metrics, including precision, recall, F1 score, false-positive rate, and latency percentiles.

### Load Testing

Locust scripts are available at:

```text
tests/performance/locustfile.py
```

Run:

```bash
uv run locust -f tests/performance/locustfile.py --host http://127.0.0.1:8000
```

Additional held-out evaluation scripts and datasets are available in:

- `datasets/`
- `src/voice_safety/datasets/`
- `docs/heldout_evaluation_report.md`

## API Overview

All application endpoints use the `/api/v1` prefix.

| Method | Endpoint | Access |
|---|---|---|
| GET | `/health` | Public |
| POST | `/calls` | Ingest / Admin |
| POST | `/calls/batch` | Ingest / Admin |
| GET | `/calls` | Ingest / Reviewer / Admin |
| GET | `/calls/{id}` | Ingest / Reviewer / Admin |
| GET | `/audits/{call_id}` | Ingest / Reviewer / Admin |
| GET | `/findings` | Reviewer / Admin |
| GET | `/incidents` | Reviewer / Admin |
| GET | `/incidents/{id}` | Reviewer / Admin |
| PATCH | `/incidents/{id}` | Reviewer / Admin |
| GET | `/analytics/overview` | Ingest / Reviewer / Admin |
| GET | `/analytics/evaluation` | Ingest / Reviewer / Admin |
| GET | `/analytics/system-status` | Ingest / Reviewer / Admin |
| GET | `/policies` | Ingest / Reviewer / Admin |
| PATCH | `/policies/{policy_id}` | Admin |

## Environment Configuration

See `.env.example` for available configuration options.

The core deterministic auditing pipeline works without an external LLM.

For optional contextual AI detection, configure:

```env
LLM_PROVIDER=openai
LLM_API_KEY=your_api_key
```

For rule-only operation:

```env
LLM_PROVIDER=none
```

Development API keys are provided for local testing only. Replace development credentials before any external deployment.

## Benchmarking & Performance

Benchmark results and test-environment details are documented in:

- [Benchmark Report](docs/benchmark_report.md)
- [Held-Out Evaluation Report](docs/heldout_evaluation_report.md)

The average arrival rate corresponding to 100,000 calls per day is approximately **1.16 calls per second**. Burst traffic and concurrent processing must also be considered when planning capacity.

Performance measurements are environment-dependent. Local Docker benchmarks should not be interpreted as production cloud guarantees.

Evaluation on synthetic datasets demonstrates implementation behavior under the tested conditions; it does not establish production detection accuracy or generalization to every real-world voice-agent conversation.

## Limitations & Future Work

- The current system audits completed transcripts rather than intercepting live speech.
- Detection quality depends on policy coverage, transcript quality, and input context.
- Deterministic rules may miss unfamiliar phrasing or produce false positives.
- External LLM accuracy and latency depend on the configured provider and have not been established through live production testing.
- Synthetic evaluation results are not equivalent to independent real-world validation.
- SQLite is intended only for local demonstration; PostgreSQL with asynchronous workers is the intended deployment architecture for higher throughput.
- Scaling toward 100,000 daily calls requires workload-specific capacity planning, monitoring, and load testing.

Potential future improvements include real-time pre-response enforcement, expanded policy coverage, additional independent evaluation datasets, and horizontally scaled worker infrastructure.

## Project Goal

The goal is to provide an auditable, reproducible, and extensible safety-verification framework for autonomous voice agents, with explicit policy checks, invariant enforcement, traceable findings, and operational visibility.
