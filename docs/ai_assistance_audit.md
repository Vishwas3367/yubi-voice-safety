# AI Assistance Audit Log

## Tools used

- Cursor Grok 4.6 (agent) for initial repository scaffolding, implementation, tests, and documentation.
- Antigravity (Gemini) for end-to-end engineering verification, bug fixes, Alembic schema implementation, dataset enrichment, and test expansion.

## Incident 1 — SQLAlchemy 2.0 `Query.get`

The initial assistant loaded calls with `db.query(Call).options(...).get(pk)`. SQLAlchemy 2.0 removes `Query.get`. Diagnosis: Session API migration. Fix: `select(Call).options(selectinload(...)).where(Call.id == pk)` via `Session.execute`.

## Incident 2 — Enum persistence vs string filters

An analytics draft compared `Call.status == "COMPLETED"` (enum **name**) while the API exposes `.value` (`completed`), and a leftover dead query remained in `AnalyticsRepository.overview`. Diagnosis: mixing SQLAlchemy enum names with domain values. Fix: compare to `CallStatus.COMPLETED` members and remove the dead query.

## Incident 3 — Treating AI confidence as truth

An early conflict-resolver sketch confirmed AI-only hits above a threshold as violations. That would violate INV-07 when rules disagree. Diagnosis: confidence is not a correctness guarantee. Fix: AI-only high-risk findings stay `unresolved` and cannot classify the call as `safe`.

## Incident 4 — Shadowing `alembic` package & placeholder migration

`alembic/__init__.py` was generated as an empty file while `pyproject.toml` configured `pythonpath = [".", "src"]`, shadowing the installed `alembic` package and breaking `from alembic import command`. Additionally, `alembic/versions/001_initial.py` had `pass` bodies. Diagnosis: module-name shadowing and stub migration. Fix: removed `alembic/__init__.py`, implemented all 10 tables/indexes/constraints in `001_initial.py`, and added an integration test running `alembic upgrade head`.

## Incident 5 — `RedactingFilter` breaking Celery dict-formatted log arguments

`RedactingFilter.filter` assumed `record.args` was always a tuple and converted dict-based log args (`Task %(name)s...`) into a tuple of keys, raising `TypeError` during Celery task execution. Fix: branch on `isinstance(record.args, dict)` vs `tuple` in `src/voice_safety/core/logging.py`.

## Incident 6 — 12-digit account number colliding with Aadhaar rule

`AADHAAR` (`\b\d{4}\s?\d{4}\s?\d{4}\b`) matched unspaced 12-digit bank account numbers in `P001` calls, causing false-positive `P006` hits on `evaluation_calls.json` (`fp=7`). Fix: prioritized `ACCOUNT` before `AADHAAR` in `redaction.py` and scoped unspaced 12-digit `AADHAAR` matching in `rule_engine.py` to Aadhaar context or spaced 4-4-4 groups.

These incidents were observed directly while building and testing the pipeline, not invented after the fact.
