# Architecture

The platform is a **post-call** voice-agent safety auditor. It does not intercept or block a live utterance. Voice systems submit transcripts; the auditor returns findings, invariant results, and incidents.

```
Voice agents
    -> REST ingest (sync or Celery)
        -> normalize + PII redact (original retained)
        -> deterministic rule engine
        -> optional LLM contextual detector
        -> conflict resolver
        -> invariant verifier
        -> risk classifier
        -> PostgreSQL (audit run, findings, incidents, events)
        -> React operations dashboard
```

## Design choices

- **Rule-first, AI-second.** Explicit violations must be caught without an API key. The LLM adapter is optional and never required for core invariants.
- **Disagreement is first-class.** AI-only critical hits become `unresolved` and cannot collapse to `safe` (INV-07).
- **Append-only audit trail.** Review decisions are new rows; completed audits are not silently rewritten (INV-08).
- **Idempotent ingest.** Same `call_id` + payload hash is replay-safe; a different payload is 409 (INV-04).
- **Sync vs async.** `AUDIT_SYNC=true` runs the pipeline in-process (tests, local demo, challenge `make run` without Redis). Docker can set `AUDIT_SYNC=false` and enqueue Celery with `task_id=audit-{call_id}`.

## Scale sketch

100,000 calls/day ≈ 1.16 cps average. Burst handling belongs on the queue, not the API thread. API persists the call and returns 202; workers scale horizontally. SQLite is for local/dev only.
