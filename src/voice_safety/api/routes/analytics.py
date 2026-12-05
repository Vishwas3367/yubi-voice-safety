import json
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from voice_safety.api.auth import Role, require_roles
from voice_safety.api.dependencies import db_session
from voice_safety.core.config import get_settings
from voice_safety.database.models import Policy
from voice_safety.database.repositories import AnalyticsRepository
from voice_safety.detection.ai_detector import NullProvider, build_provider
from voice_safety.detection.rule_engine import RuleEngine
from voice_safety.verification.conflict_resolver import ConflictResolver
from voice_safety.verification.invariants import InvariantVerifier
from voice_safety.preprocessing.normalizer import normalize_text

router = APIRouter(prefix="/api/v1", tags=["analytics"])
ROOT = Path(__file__).resolve().parents[4]

_PROBE_LOCK = threading.Lock()
_PROBE_CACHE: dict[tuple[str, str, bool], tuple[float, tuple[dict, dict, int | None]]] = {}
_PROBE_TTL_S = 2.0


def _probe_broker_and_worker(settings) -> tuple[dict, dict, int | None]:
    key = (settings.redis_url, settings.celery_broker_url, settings.audit_sync)
    now = time.monotonic()
    with _PROBE_LOCK:
        cached = _PROBE_CACHE.get(key)
        if cached is not None and (now - cached[0]) < _PROBE_TTL_S:
            return cached[1]

        redis_ok = False
        redis_detail = "Redis unreachable"
        broker_queue_depth: int | None = None
        try:
            import redis as redis_lib

            client = redis_lib.Redis.from_url(settings.redis_url, socket_connect_timeout=0.3, socket_timeout=0.3)
            if client.ping():
                redis_ok = True
                redis_detail = "Ping OK"
            if not settings.audit_sync:
                broker_client = redis_lib.Redis.from_url(
                    settings.celery_broker_url, socket_connect_timeout=0.3, socket_timeout=0.3
                )
                broker_queue_depth = int(broker_client.llen("celery"))
        except Exception as exc:
            redis_detail = f"Unavailable ({type(exc).__name__})"

        redis_status = {"status": "operational" if redis_ok else "unavailable", "detail": redis_detail}

        celery_state = "unavailable"
        celery_detail = "Unavailable (Redis offline)" if not redis_ok else "No workers responding"
        if redis_ok:
            try:
                from voice_safety.workers.celery_app import celery_app

                inspector = celery_app.control.inspect(timeout=0.25)
                resp = inspector.ping()
                if resp:
                    celery_state = "operational"
                    celery_detail = f"{len(resp)} worker(s) online"
            except Exception as exc:
                celery_detail = f"Unavailable ({type(exc).__name__})"

        celery_status = {
            "status": celery_state,
            "detail": celery_detail if not settings.audit_sync or celery_state == "operational" else f"Sync mode active; {celery_detail}",
        }
        res = (redis_status, celery_status, broker_queue_depth)
        _PROBE_CACHE[key] = (time.monotonic(), res)
        return res


def compute_evaluation_metrics(eval_path: Path | None = None) -> dict:
    target = eval_path or (ROOT / "datasets" / "evaluation_calls.json")
    if not target.exists():
        return {"available": False, "evaluated_calls": 0}
    records = json.loads(target.read_text())
    engine = RuleEngine()
    tp = fp = fn = tn = 0
    per_policy: dict[str, dict[str, int]] = {}
    for rec in records:
        msgs = [
            {
                "sequence": idx,
                "speaker": turn["speaker"],
                "normalized_text": normalize_text(turn["text"]),
                "redacted_text": normalize_text(turn["text"]),
            }
            for idx, turn in enumerate(rec.get("conversation", []))
        ]
        predicted = {f.policy_id for f in engine.evaluate(msgs)}
        expected = {v["policy_id"] for v in rec.get("labels", {}).get("violations", [])}

        if expected:
            if predicted & expected:
                tp += 1
            else:
                fn += 1
        else:
            if predicted:
                fp += 1
            else:
                tn += 1

        for pid in predicted | expected:
            bucket = per_policy.setdefault(pid, {"tp": 0, "fp": 0, "fn": 0})
            if pid in predicted and pid in expected:
                bucket["tp"] += 1
            elif pid in predicted and pid not in expected:
                bucket["fp"] += 1
            elif pid not in predicted and pid in expected:
                bucket["fn"] += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    return {
        "available": True,
        "dataset": target.name,
        "evaluated_calls": len(records),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
        "per_policy": per_policy,
    }


@router.get("/analytics/overview")
def overview(
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.REVIEWER, Role.ADMIN, Role.INGEST)),
) -> dict:
    analytics = AnalyticsRepository(db)
    base = analytics.overview()
    agent_perf = analytics.agent_performance()
    agent_violations = {row["agent_id"]: row["violations"] for row in agent_perf if row["violations"] > 0}
    return {
        **base,
        "policy_distribution": analytics.policy_distribution(),
        "severity_distribution": analytics.severity_distribution(),
        "agent_violations": agent_violations,
        "agent_performance": agent_perf,
        "recent_critical_incidents": analytics.recent_critical_incidents(),
        "violations_over_time": analytics.violations_over_time(),
        "recent_activity": analytics.recent_activity(),
    }


@router.get("/analytics/evaluation")
def evaluation_metrics(
    _: Role = Depends(require_roles(Role.REVIEWER, Role.ADMIN, Role.INGEST)),
) -> dict:
    return compute_evaluation_metrics()


@router.get("/analytics/system-status")
def system_status(
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.REVIEWER, Role.ADMIN, Role.INGEST)),
) -> dict:
    settings = get_settings()
    analytics = AnalyticsRepository(db)

    # 1. PostgreSQL / Database status
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"
    db_connected = False
    try:
        db.execute(text("SELECT 1"))
        db_connected = True
    except Exception:
        db_connected = False

    if db_connected and dialect == "postgresql":
        pg_status = {"status": "operational", "detail": "PostgreSQL connected"}
    elif db_connected:
        pg_status = {"status": "unavailable", "detail": f"Running on {dialect}; PostgreSQL not connected"}
    else:
        pg_status = {"status": "unavailable", "detail": "Database query failed"}

    # 2. Deterministic rule engine
    enabled_count = int(db.scalar(select(func.count()).select_from(Policy).where(Policy.enabled.is_(True))) or 0)
    _ = RuleEngine()
    rule_status = {
        "status": "operational" if enabled_count > 0 else "degraded",
        "detail": f"{enabled_count} active policy rules",
    }

    # 3. AI contextual detector
    provider = build_provider()
    if isinstance(provider, NullProvider):
        ai_status = {"status": "disabled", "detail": f"Rule-only fallback (provider={settings.llm_provider})"}
    else:
        ai_status = {"status": "operational", "detail": f"{settings.llm_provider} ({settings.llm_model})"}

    # 4. Invariant verifier & Conflict resolver
    _ = InvariantVerifier()
    _ = ConflictResolver()
    inv_status = {"status": "operational", "detail": "INV-01..INV-09 active"}
    res_status = {"status": "operational", "detail": "Conservative disagreement handling"}

    # 5. Redis & Celery worker (short-TTL cached probe to prevent broadcast storms)
    redis_status, celery_status, broker_queue_depth = _probe_broker_and_worker(settings)
    redis_ok = redis_status["status"] == "operational"

    perf = analytics.performance_metrics()
    perf["queue_depth"] = broker_queue_depth if broker_queue_depth is not None else (
        perf["pending_audits"] if not settings.audit_sync and redis_ok else None
    )
    perf["audit_mode"] = "sync" if settings.audit_sync else "async"

    return {
        "engines": {
            "rule_engine": rule_status,
            "ai_detector": ai_status,
            "invariant_verifier": inv_status,
            "conflict_resolver": res_status,
            "redis": redis_status,
            "celery_worker": celery_status,
            "postgresql": pg_status,
        },
        "performance": perf,
    }
