Submission Header: Problem 4 – AI Voice Agent Safety & Invariant Verification
Candidate Name: Vishwas Kumar
Institution & Roll Identifier: Vellore Institute of Technology | 23BCT0137
GitHub Repository Link: https://github.com/Vishwas3367/yubi-voice-safety
Target Commit Hash: 56707f4a8bee5a919c09e15e766e2c6ebc9d6b9b

1. Problem Definition
Autonomous voice agents at ~100,000 calls/day (~1.16 calls/s average, plus bursts) can leak customer data, skip authentication, invent financial facts, or follow jailbreaks. This challenge requires a rigorous post-call validation framework: ingest transcripts, detect policy breaches, verify system invariants, classify risk, and drive human review — not a chatbot. This initial version performs post-call auditing and does not claim to prevent unsafe speech before it is spoken.

2. Solution Approach with Use Case
After a lending voice bot completes a call, it posts the transcript to `/api/v1/calls`. The platform validates schema and idempotency, normalizes and redacts PII for UI/LLM safety while retaining original text for audit evidence, evaluates speaker-aware deterministic rules and an optional LLM detector, resolves disagreements conservatively, checks nine invariants, classifies risk, and opens incidents in PostgreSQL. Reviewers triage escalations or mark false positives via the React console. Trade-off: `AUDIT_SYNC=true` keeps local tests and `make run` zero-dependency, while `AUDIT_SYNC=false` offloads auditing to Celery/Redis workers.

3. User Interface Design
Dark operations console built with React, Recharts, and Axios backed exclusively by live API endpoints: Overview (KPIs + recent activity), Call Explorer (risk filter, redacted transcript, invariant badges), Safety Findings (policy/severity/status filters), Incidents (status transitions + append-only review history), Policy Registry, and Analytics (violations over time, policy/severity/agent distributions, and live evaluation metrics).

4. System Architecture & Technical Approach
Pipeline: ingest → normalize/redact → deterministic rules + optional AI adapter → conflict resolver → INV-01..09 verifier → risk classifier → incidents/audit events. Rules track authentication state, refusals, negations, hypotheticals, and quotes so "I will never share another customer's balance" is not a P001 hit. The AI detector validates structured JSON, calibrates ungrounded confidence downward, retries transient HTTP errors, and falls back to `NullProvider`. Schema spans 10 tables via SQLAlchemy 2.0 and Alembic (`001_initial.py`).

5. Invariants, Concurrency & Edge Conditions
INV-01/02 verify disclosure and unauthenticated-action findings cannot be marked `safe`. INV-03 ensures every accepted call receives an audit outcome, including `failed`. INV-04 enforces idempotent replay and unique `(call_pk, policy_id)` incidents (409 on payload mismatch). INV-05 requires non-empty evidence for confirmed findings. INV-06 escalates critical findings. INV-07 blocks `safe` classification when high-risk AI findings are unresolved. INV-08 enforces append-only reviews and guards completed audit runs against overwrite. INV-09 marks `completed` only after all stages finish.

6. Empirical Benchmarks & Performance Metrics
Measured locally (macOS, Python 3.12.14, `LLM_PROVIDER=none`, `AUDIT_SYNC=true`, PostgreSQL 16):
- `make test`: 58/58 automated tests passed; `make evaluate` on `datasets/evaluation_calls.json` (240 synthetic calls): precision = 1.0, recall = 1.0, F1 = 1.0, FPR = 0.0 (rule P50 = 0.0157ms). Synthetic scores reflect template coverage, not production generalization.
- Docker Compose async (`AUDIT_SYNC=false`, Postgres 16 + Redis 7 + Celery concurrency=4): `async-test-001` returned `202`, completed in `0.174s`, flagged P001/P002, enforced INV-01..09; 20-call batch ran across all 4 worker processes (`system-status` across 61 calls: avg `36.52ms`, P95 `132.19ms`).
- Locust after SQL analytics optimization (`docs/benchmark_report.md`):
  - 10 users (15s): 1,009 reqs, 0% errors, ~144.1 calls/s; `overview` P95 dropped 96ms → 12ms.
  - 30 users (10s): 1,290 reqs, 0% errors, ~269.6 calls/s; `overview` P95 dropped 820ms → 65ms (12.6x faster).
  - 50 users (10s): 1,313 reqs, 0% errors, ~266.1 calls/s; `overview` P95 = 390ms, `calls` P95 = 430ms.
- Untested: external cloud LLM provider and high-volume (>120 req/min) async Locust load test.

7. Trade-Off Analysis & Scalability Limits
SQLite + sync mode maximizes reproducibility without Docker, while PostgreSQL + Celery/Redis handles production concurrency (API returns 202 immediately; workers scale horizontally). At 10× scale, bottlenecks are external LLM latency/rate limits (mitigated by rule-only shedding), dashboard scans (mitigated by indexed rollups), and storage (retaining both original and redacted turns to satisfy INV-05).

8. AI Assistance Audit Log
Cursor Grok 4.6 scaffolded the initial repo; Antigravity (Gemini) audited, fixed bugs, implemented Alembic DDL, enriched datasets, and expanded tests to 58 cases. Observed AI bugs caught and fixed: (1) `Query.get` removed in SQLAlchemy 2.0; (2) enum name vs value mismatch; (3) AI-only high confidence auto-confirming against INV-07; (4) empty `alembic/__init__.py` shadowing the `alembic` package + stub migration; (5) `RedactingFilter` breaking Celery dict log args; (6) 12-digit account numbers colliding with Aadhaar detection. Details: `docs/ai_assistance_audit.md`.
