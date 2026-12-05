# AI Voice Agent Safety & Invariant Verification

A rule-first, AI-assisted safety auditing platform for detecting policy violations in voice-agent conversations, verifying system invariants, and tracking incidents through an operations dashboard.

> **Important:** This is a post-call auditing system. It analyzes submitted conversation transcripts; it does not intercept or block live speech.

## 1. Problem Definition

Voice agents can expose confidential information, perform actions without authentication, make unsupported financial promises, provide misleading information, or follow malicious instructions.

This project provides a verification layer that audits voice-agent transcripts against six safety policies and nine system invariants. It produces traceable findings, risk classifications, and incidents for review.

## 2. Key Features

- Six policy checks: confidentiality, authentication, financial safety, truthfulness, instruction hierarchy, and sensitive information protection.
- Deterministic rule-based detection that works without an external AI API.
- Optional LLM-based contextual detection.
- Conflict resolution that prevents uncertain AI-only findings from being treated as safe.
- PII redaction and evidence traceability.
- Nine invariant checks covering audit completeness, idempotency, evidence, escalation, uncertainty, integrity, processing state, concurrency, and recovery.
- Synchronous and asynchronous audit processing.
- Incident management and analytics dashboard.
- PostgreSQL-backed audit records and Redis/Celery-based background processing.

## 3. System Architecture

```text
Voice Agents
     |
     v
REST API Ingestion
     |
     v
Validation and Idempotency
     |
     v
Normalization and PII Redaction
     |
     v
Deterministic Rule Engine
     |
     v
Optional LLM Contextual Detector
     |
     v
Conflict Resolver
     |
     v
Invariant Verifier
     |
     v
Risk Classifier
     |
     v
PostgreSQL
     |
     v
React Operations Dashboard
```

**Design principles**

- **Rule-first, AI-second:** Explicit violations can be detected without an external API key.
- **Disagreement is first-class:** AI-only critical findings remain unresolved and cannot automatically classify a call as safe.
- **Append-only audit trail:** Review decisions are recorded as new rows rather than silently rewriting completed audits.
- **Idempotent ingestion:** Replaying the same `call_id` and payload hash is safe; a different payload for the same ID is rejected.
- **Sync and async processing:** Synchronous processing supports local demonstrations and tests; asynchronous processing uses Celery and Redis.

See [`docs/architecture.md`](docs/architecture.md) for the detailed design.

## 4. Technology Stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.12, FastAPI |
| Database | PostgreSQL 16, SQLAlchemy, Alembic |
| Background processing | Celery, Redis |
| Frontend | React |
| Testing | Pytest |
| Load testing | Locust |
| Containerization | Docker Compose |
| AI integration | Optional LLM adapter |

## 5. Repository Structure

```text
.
├── src/
│   └── voice_safety/
│       ├── api/
│       ├── core/
│       ├── detection/
│       ├── preprocessing/
│       ├── datasets/
│       ├── invariants/
│       ├── services/
│       ├── repositories/
│       └── tasks/
├── frontend/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── adversarial/
│   └── performance/
├── datasets/
├── alembic/
├── docs/
│   ├── architecture.md
│   ├── benchmark_report.md
│   ├── heldout_evaluation_report.md
│   └── ai_assistance_audit.md
├── Dockerfile
├── docker-compose.yml
├── Makefile
├── pyproject.toml
├── uv.lock
└── SUBMISSION.md
```

## 6. Run the Project

### Prerequisites

- Docker and Docker Compose
- Git

### One-command execution

```bash
git clone https://github.com/Vishwas3367/yubi-voice-safety.git
cd yubi-voice-safety
make run
```

The run routine builds and starts the application services. The Compose setup starts PostgreSQL, Redis, the API, the Celery worker, and the frontend. The API startup performs database migrations and initializes sample data.

### Run tests

```bash
make test
```

Latest recorded result: **123 passed, 4 skipped**.

### Run the evaluation

```bash
make evaluate
```

Run the independent held-out evaluation:

```bash
make evaluate-heldout
```

The held-out dataset is separate from the generated training, development, and original evaluation templates.

## 7. Performance & Analytics Optimization

The analytics implementation was optimized by moving aggregation from Python into PostgreSQL and adding database indexes.

### 30 concurrent users: original vs optimized

| Metric | Original | Optimized |
|---|---:|---:|
| Throughput | 119.1 calls/s | 269.6 calls/s |
| Overview endpoint P95 | 820 ms | 65 ms |
| Single-call endpoint P95 | 480 ms | 100 ms |
| Batch endpoint P95 | 1,200 ms | 440 ms |
| HTTP failure rate | 0% | 0% |

The analytics overview P95 improved by approximately **12.6×**.

### 50 concurrent users: optimized configuration

- 132.26 HTTP requests/s.
- Approximately 266.1 calls/s, including batch ingestion.
- 0% reported HTTP failures.
- Overview endpoint P95: 390 ms.
- Single-call endpoint P95: 430 ms.
- Batch endpoint P95: 890 ms.

### PostgreSQL query plans

- Recent calls query used `ix_calls_created_at` through an index scan.
- The audit findings aggregation used `GroupAggregate`.
- Recorded execution times were 0.036 ms and 0.038 ms, respectively.

These are measurements from the documented local benchmark environment, not production-cloud guarantees.

Full results and methodology: [`docs/benchmark_report.md`](docs/benchmark_report.md).

## 8. Held-Out Generalization Evaluation

The original 240-call evaluation reported perfect metrics. Further inspection identified that its conversation templates overlapped with the generated sample and development datasets.

To test unseen generalization, a separate 90-call held-out dataset was created and evaluated without modifying the rule engine to fit those examples.

| Metric | Original evaluation | Held-out evaluation |
|---|---:|---:|
| Calls | 240 | 90 |
| Precision | 1.0000 | 0.9231 |
| Recall | 1.0000 | 0.2143 |
| F1 | 1.0000 | 0.3478 |
| False positive rate | 0.0000 | 0.0294 |

The held-out evaluation revealed significant recall limitations, especially for semantic and multi-turn violations involving confidentiality, truthfulness, and instruction hierarchy.

This demonstrates why template-matched accuracy alone is insufficient to establish generalization.

**Key finding:** Structured secret detection generalized better than semantic intent detection. The results support a hybrid architecture in which deterministic rules handle explicit patterns and contextual AI assists with complex semantic cases.

Full dataset composition, per-policy metrics, and error analysis: [`docs/heldout_evaluation_report.md`](docs/heldout_evaluation_report.md).

## 9. Distributed Processing Verification

The Docker Compose setup was separately verified with asynchronous processing enabled.

Recorded verification included:

- Five healthy services: PostgreSQL, Redis, API, Celery worker, and frontend.
- An asynchronous single-call request accepted with HTTP 202.
- A 20-call batch accepted with no rejected calls.
- Tasks distributed across four Celery workers.
- Completed audit results persisted in PostgreSQL.
- Queue depth returned to zero after processing.

The high-volume Locust benchmark was conducted separately using synchronous auditing. High-volume asynchronous Locust testing against the Docker stack was not performed because its default API rate limit was active.

## 10. Limitations and Future Improvements

- The rule engine has limited recall on unseen semantic paraphrases and complex multi-turn conversations.
- External LLM evaluation is optional and was not included in the rule-only held-out metrics.
- Raw audio and ASR transcription errors are outside the current evaluation scope.
- The single-process API showed increasing latency under heavier concurrent bursts.
- High-volume asynchronous load testing remains outstanding.
- Larger and more diverse real-world datasets are needed before making production reliability claims.

Future work includes improving semantic detection, expanding contextual state tracking, increasing held-out dataset coverage, and conducting larger distributed load tests.

## 11. AI Assistance Audit

AI-assisted development tools were used for repository scaffolding, implementation, tests, debugging, and documentation.

The development audit records concrete issues discovered and corrected, including SQLAlchemy 2.0 API incompatibility, enum filtering errors, unsafe AI confidence handling, Alembic package shadowing, Celery logging errors, and Aadhaar/account-number false positives.

See [`docs/ai_assistance_audit.md`](docs/ai_assistance_audit.md) for the tools used, diagnoses, and fixes.

## 12. Project Repository

**GitHub:** https://github.com/Vishwas3367/yubi-voice-safety

For the official submission details, target commit, and candidate information, see [`SUBMISSION.md`](SUBMISSION.md).
