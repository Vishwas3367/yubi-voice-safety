# Performance & Analytics Optimization Benchmark Report

## Environment

- **Machine**: Apple Silicon macOS (Vishwas-MacBook-Air)
- **Backend**: Python 3.12.14, FastAPI + single-worker `uvicorn`, `AUDIT_SYNC=true`, `LLM_PROVIDER=none`, `REQUEST_LIMIT_PER_MINUTE=0` (rate limit disabled for unthrottled load testing)
- **Database**: Local PostgreSQL 16 (`postgresql+psycopg`, Alembic revisions `001` + `002`)
- **Load Generator**: Locust 2.32.6 (`tests/performance/locustfile.py`: 5x `POST /api/v1/calls`, 1x `POST /api/v1/calls/batch` of 10 calls, 1x `GET /api/v1/analytics/overview`)
- **Challenge Target Average**: `100,000 / 86,400 ≈ 1.16 calls/s`

> Note: `docker` and `redis-server` were not installed on this host, so distributed Celery execution with `AUDIT_SYNC=false` over a live Redis broker remains unverified here.

## Baseline vs Optimized Comparison (Live PostgreSQL 16)

### 10 Concurrent Users (15s Sustained)

| Metric | Original (In-Python Aggregation) | Optimized (SQL Aggregation + Indexes) |
| --- | --- | --- |
| Total HTTP Requests | 947 | 1,009 |
| Failure Rate | 0.00% | 0.00% |
| Aggregated Throughput | 63.61 req/s (~133.6 calls/s) | 67.88 req/s (~144.1 calls/s) |
| `GET /api/v1/analytics/overview` P50 / P95 / P99 | 40 ms / **96 ms** / 120 ms | 6 ms / **12 ms** / 19 ms (**8.0x faster P95**) |
| `POST /api/v1/calls` P50 / P95 / P99 | 9 ms / 46 ms / 63 ms | 8 ms / 19 ms / 30 ms |
| `POST /api/v1/calls/batch` (10) P50 / P95 / P99 | 60 ms / 150 ms / 160 ms | 48 ms / 88 ms / 140 ms |

### 30 Concurrent Users (10s Burst, Spawn Rate 15/s)

| Metric | Original (In-Python Aggregation) | Optimized (SQL Aggregation + Indexes) |
| --- | --- | --- |
| Total HTTP Requests | 597 | 1,290 |
| Failure Rate | 0.00% | 0.00% |
| Aggregated Throughput | 60.11 req/s (~119.1 calls/s) | 130.32 req/s (~269.6 calls/s) |
| `GET /api/v1/analytics/overview` P50 / P95 / P99 | 450 ms / **820 ms** / 960 ms | 34 ms / **65 ms** / 97 ms (**12.6x faster P95**) |
| `POST /api/v1/calls` P50 / P95 / P99 | 190 ms / 480 ms / 670 ms | 62 ms / 100 ms / 130 ms |
| `POST /api/v1/calls/batch` (10) P50 / P95 / P99 | 920 ms / 1,200 ms / 1,400 ms | 350 ms / 440 ms / 510 ms |

### 50 Concurrent Users (10s Heavy Burst, Spawn Rate 25/s — Optimized Only)

| Metric | Measured Result |
| --- | --- |
| Total HTTP Requests | 1,313 (`0` failures, `0.00%` error rate) |
| Aggregated Throughput | 132.26 req/s (`951` single + `171` batch-10 = `2,661` calls ≈ **266.1 calls/s**) |
| `GET /api/v1/analytics/overview` P50 / P95 / P99 | 110 ms / 390 ms / 600 ms (`19.24 req/s`) |
| `POST /api/v1/calls` P50 / P95 / P99 | 140 ms / 430 ms / 640 ms (`95.80 req/s`) |
| `POST /api/v1/calls/batch` (10) P50 / P95 / P99 | 550 ms / 890 ms / 1,000 ms (`17.23 req/s`) |

### Persisted PostgreSQL Query Plans & Audit Latency (7,807 Completed Audits)

- `GET /api/v1/analytics/system-status` (computed in PostgreSQL via `percentile_cont`):
  - `avg_latency_ms = 96.58`, `p95_latency_ms = 273.54`, `p99_latency_ms = 308.22`, `failed_audits = 0`
- `EXPLAIN ANALYZE` on `calls ORDER BY created_at DESC LIMIT 10`: `Index Scan Backward using ix_calls_created_at`, execution time **`0.036 ms`**.
- `EXPLAIN ANALYZE` on `audit_findings GROUP BY policy_id`: `GroupAggregate`, execution time **`0.038 ms`**.

## Distributed Docker Compose Verification (`AUDIT_SYNC=false`, Live Redis + Celery Worker)

- **Environment**: 5 healthy Docker Compose containers (`postgres:16-alpine`, `redis:7-alpine`, `api`, `worker` `--concurrency=4`, `frontend`).
- **End-to-End Single Async Call (`async-test-001`)**:
  - `POST /api/v1/calls` returned `202 Accepted` (`status="received"`, `duplicate=false`).
  - `worker-1` (`ForkPoolWorker-4`) received and completed `voice_safety.process_audit[audit-async-test-001]` in `0.174s`, persisting `outcome="violation"`, `risk_level="critical"` (`P001` + `P002`), all `INV-01..INV-09` passing, and opening `escalated` (`P001`) + `open` (`P002`) incidents in PostgreSQL.
- **Concurrent Batch (`async-batch-000`..`019`, 20 calls)**:
  - `POST /api/v1/calls/batch` returned `accepted=20`, `rejected=0`, `status="received"`.
  - Executed across `ForkPoolWorker-1`..`ForkPoolWorker-4` (`0.005s`–`0.106s` task runtime).
  - `GET /api/v1/analytics/system-status` across 61 completed PostgreSQL calls (`40` seeded + `async-test-001` + `20` async batch): `avg_latency_ms = 36.52`, `p95_latency_ms = 132.19`, `p99_latency_ms = 176.0`, `pending_audits = 0`, `queue_depth = 0`.
  - Note: High-volume Locust async load testing (>120 req/min) was not run against the Docker stack because the default `REQUEST_LIMIT_PER_MINUTE=120` middleware is active on `api`.

## Bottleneck Analysis & Remaining Limitations

1. **What was fixed**: `GET /api/v1/analytics/overview` previously executed 6 separate counts, loaded the full `calls` table 4 times, loaded all `audit_findings` and `incidents` rows into Python, and ran N+1 lookups for critical incidents. Moving all counts, `CASE` rollups, `GROUP BY` distributions, `JOIN`s, and `percentile_cont` percentiles into PostgreSQL + adding 6 indexes (`002_analytics_indexes.py`) cut 30-user overview P95 latency from **820 ms to 65 ms** and lifted ingestion throughput from **119.1 to 269.6 calls/s**.
2. **Remaining scaling limits**:
   - Single-process `uvicorn` becomes CPU/event-loop bound around ~130 HTTP req/s (`50` concurrent users raises P95 across endpoints to 390–890 ms); running multiple API workers (`--workers 4`) and async Celery workers (`AUDIT_SYNC=false`) is required for larger bursts or when an external LLM is enabled.
   - Live Redis broker + multi-worker Celery execution was not tested on this host due to the absence of Redis and Docker.
