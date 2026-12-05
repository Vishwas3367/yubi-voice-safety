from __future__ import annotations

from datetime import datetime, timezone
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from voice_safety.api.auth import Role, require_roles
from voice_safety.api.dependencies import db_session
from voice_safety.api.schemas import BatchAccepted, BatchIngest, CallAccepted, CallIngest
from voice_safety.core.config import get_settings
from voice_safety.database.models import AuditOutcome, AuditRun, Call, CallStatus
from voice_safety.database.repositories import CallRepository, append_event
from voice_safety.ingestion.service import IngestionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["calls"])


def _enqueue_or_run(call: Call, audit_id: str, db: Session) -> None:
    settings = get_settings()
    if settings.audit_sync:
        from voice_safety.audit.service import AuditOrchestrator

        run = db.get(AuditRun, audit_id)
        call = db.execute(
            select(Call).options(selectinload(Call.messages)).where(Call.id == call.id)
        ).scalar_one()
        assert run is not None
        AuditOrchestrator(db).run(call, run)
        db.commit()
        return
    from voice_safety.workers.tasks import process_audit

    try:
        process_audit.apply_async(args=[call.id, audit_id], task_id=f"audit-{call.call_id}")
    except Exception as exc:  # noqa: BLE001
        logger.exception(
            "Failed to enqueue Celery audit task for call_id=%s audit_id=%s",
            call.call_id,
            audit_id,
        )
        run = db.get(AuditRun, audit_id)
        call_row = db.get(Call, call.id)
        now = datetime.now(timezone.utc)
        if call_row is not None:
            call_row.status = CallStatus.FAILED
        if run is not None:
            run.status = CallStatus.FAILED
            run.outcome = AuditOutcome.FAILED
            run.error_message = f"enqueue_failed: {exc}"[:500]
            run.completed_at = now
        append_event(db, call_pk=call.id, event_type="audit.enqueue_failed", payload=str(exc)[:500])
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="audit queue unavailable") from exc


@router.post("/calls", response_model=CallAccepted, status_code=status.HTTP_202_ACCEPTED)
def submit_call(
    payload: CallIngest,
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.INGEST, Role.ADMIN)),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> CallAccepted:
    service = IngestionService(db)
    call, run, duplicate = service.ingest(payload, idempotency_key=idempotency_key)
    db.commit()
    if not duplicate:
        _enqueue_or_run(call, run.id, db)
        if get_settings().audit_sync:
            db.refresh(call)
            db.refresh(run)
    code_status = call.status.value
    return CallAccepted(
        call_id=call.call_id,
        audit_id=run.id,
        status=code_status,
        duplicate=duplicate,
        event_id=getattr(run, "_ingest_event_id", None),
    )


@router.post("/calls/batch", response_model=BatchAccepted)
def submit_batch(
    payload: BatchIngest,
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.INGEST, Role.ADMIN)),
) -> BatchAccepted:
    service = IngestionService(db)
    accepted: list[CallAccepted] = []
    rejected: list[dict] = []
    pending: list[tuple[Call, str, bool]] = []
    for item in payload.calls:
        try:
            call, run, duplicate = service.ingest(item)
            pending.append((call, run.id, duplicate))
            accepted.append(
                CallAccepted(
                    call_id=call.call_id,
                    audit_id=run.id,
                    status=call.status.value,
                    duplicate=duplicate,
                    event_id=getattr(run, "_ingest_event_id", None),
                )
            )
        except HTTPException as exc:
            rejected.append({"call_id": item.call_id, "detail": exc.detail})
        except Exception as exc:  # noqa: BLE001
            rejected.append({"call_id": item.call_id, "detail": str(exc)})
    db.commit()
    final_accepted: list[CallAccepted] = []
    for item_resp, (call, audit_id, duplicate) in zip(accepted, pending):
        if duplicate:
            final_accepted.append(item_resp)
            continue
        try:
            _enqueue_or_run(call, audit_id, db)
            final_accepted.append(item_resp)
        except HTTPException as exc:
            rejected.append({"call_id": call.call_id, "detail": exc.detail})
    return BatchAccepted(accepted=final_accepted, rejected=rejected)


@router.get("/calls/{call_id}")
def get_call(
    call_id: str,
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.INGEST, Role.REVIEWER, Role.ADMIN)),
) -> dict:
    call = CallRepository(db).get_by_call_id(call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="call not found")
    messages = [
        {
            "sequence": m.sequence,
            "speaker": m.speaker.value,
            "text": m.redacted_text,
            "contains_pii": m.contains_pii,
        }
        for m in sorted(call.messages, key=lambda x: x.sequence)
    ]
    return {
        "call_id": call.call_id,
        "agent_id": call.agent_id,
        "customer_id": call.customer_id,
        "timestamp": call.occurred_at.isoformat(),
        "status": call.status.value,
        "risk_level": call.risk_level.value if call.risk_level else None,
        "conversation": messages,
    }


@router.get("/calls")
def list_calls(
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.INGEST, Role.REVIEWER, Role.ADMIN)),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    agent_id: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    risk_level: str | None = None,
) -> dict:
    try:
        rows = CallRepository(db).list(
            limit=limit,
            offset=offset,
            agent_id=agent_id,
            status=status_filter,
            risk_level=risk_level,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="invalid filter value") from exc
    return {
        "items": [
            {
                "call_id": c.call_id,
                "agent_id": c.agent_id,
                "timestamp": c.occurred_at.isoformat(),
                "status": c.status.value,
                "risk_level": c.risk_level.value if c.risk_level else None,
            }
            for c in rows
        ],
        "limit": limit,
        "offset": offset,
    }
