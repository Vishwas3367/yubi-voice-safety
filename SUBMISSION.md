# YUBI ENGINEERING CAMPUS CHALLENGE
## Problem 4 — AI Voice Agent Safety & Invariant Verification

| Submission detail | Value |
|---|---|
| **Candidate** | Vishwas Kumar |
| **Institution / Roll ID** | Vellore Institute of Technology / 23BCT0137 |
| **Repository** | [github.com/Vishwas3367/yubi-voice-safety](https://github.com/Vishwas3367/yubi-voice-safety) |
| **Target commit** | 378d419e3921478187de6e4b264972a6259a3788 |

---

### 1. Problem Definition

At approximately 100,000 calls per day, autonomous voice agents may expose customer data, bypass authentication, provide unsupported financial claims, or follow malicious instructions. This project detects and investigates such failures, preserves evidence, and routes serious cases for human review. It is a **post-call auditing framework**, not a real-time speech blocker.

### 2. Solution Approach & Use Case

After a lending voice-bot call, its service submits the transcript to the ingestion API. The platform validates the payload, prevents duplicate processing, normalizes and redacts sensitive data, evaluates policies, verifies invariants, assigns risk, and creates findings or incidents. Reviewers inspect evidence and update case status in the dashboard.

**Design choice:** deterministic rules provide predictable, low-latency coverage. An optional AI detector adds contextual analysis; disagreements are resolved conservatively. Synchronous mode supports local execution, while Celery/Redis enables asynchronous processing.

### 3. User Interface Design

The React operations dashboard includes:
- **Overview:** KPIs and recent activity.
- **Call Explorer:** risk-filtered calls, redacted transcripts, invariant status.
- **Findings & Incidents:** policy/severity filters, status updates, review history.
- **Policy Registry & Analytics:** policy visibility, trends, distributions, evaluation metrics.

The dashboard reads from backend APIs rather than hard-coded data.

### 4. System Architecture & Technical Approach

**Pipeline:** ingestion → validation/idempotency → normalization and PII redaction → deterministic rules + optional AI detector → conflict resolution → INV-01…INV-09 verification → risk classification → incident/audit persistence.

FastAPI exposes the service. SQLAlchemy 2.0 and Alembic manage relational data and schema changes; PostgreSQL stores calls, findings, incidents, and audit history. Redis brokers Celery tasks. React is served through Nginx. The rule engine considers speaker, authentication context, negation, refusal, hypotheticals, and quoted speech. The AI adapter validates structured output and supports a null-provider fallback.

### 5. Invariants, Concurrency & Edge Conditions

Nine invariants cover audit completeness, idempotent replay, evidence traceability, critical-risk escalation, uncertainty handling, append-only audit integrity, processing-state consistency, concurrency safety, and retry/recovery. Database uniqueness and guarded transitions protect against duplicate findings and conflicting updates.

Tests target duplicate submissions, payload conflicts, missing or ambiguous evidence, adversarial phrasing, authentication boundaries, concurrent processing, and recovery. Current suite: **123 passed, 4 skipped**.

### 6. Empirical Benchmarks & Performance Metrics

| Measurement | Result |
|---|---:|
| Automated tests | **123 passed / 4 skipped** |
| Synthetic evaluation set | 240 calls |
| Precision / Recall / F1 | 1.00 / 1.00 / 1.00 |
| Rule latency (P50 / P95 / P99) | 0.1517 / 0.3137 / 0.322 ms |
| API throughput, concurrency 100 | ~102 requests/s |
| Mixed-traffic throughput | ~233.84 calls/s |
| Celery audit throughput, concurrency 4 | ~352–371 audits/s |

**Environment:** Apple M4, 10 CPU cores, 16 GB RAM, macOS 27.2.1; Docker Compose, Python 3.12, PostgreSQL 16, Redis 7, FastAPI/Uvicorn, Celery. Performance runs used rule-only mode (`LLM_PROVIDER=none`). Services shared host resources; results are local measurements, not production guarantees.

The 240-call evaluation set overlaps development data. Perfect scores indicate regression-set performance, **not blind generalization**. Held-out datasets are diagnostic, not untouched independent validation. External live-LLM performance has not been benchmarked.

### 7. Trade-Off Analysis & Scalability Limits

Rule-first evaluation reduces latency and reliance on external models, but nuanced language may need contextual review. Async workers decouple ingestion from auditing and scale horizontally. At 10× load, likely pressure points include database writes/indexes, queue depth, dashboard aggregation, transcript retention, and LLM latency/rate limits. Mitigations include queue monitoring, retention policies, pre-aggregated analytics, worker autoscaling, and a transactional outbox for reliable database-to-queue publication.

### 8. AI Assistance Audit Log

**Tools:** Cursor (Grok 4.6), Antigravity (Gemini), and ChatGPT (GPT-6) supported scaffolding, review, debugging, tests, and documentation. Generated changes were reviewed and verified.

**Flawed suggestions caught and fixed:** SQLAlchemy 1.x `Query.get` usage; enum name/value mismatches; an AI high-confidence finding incorrectly overriding an invariant; a local `alembic` package shadowing the migration tool; Celery logging filters mishandling dictionary arguments; and Aadhaar detection colliding with 12-digit account identifiers. Fixes were checked with regression tests. Details: `docs/ai_assistance_audit.md`.
