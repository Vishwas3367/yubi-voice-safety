from __future__ import annotations

from datetime import datetime, timezone
import json

from celery import Task
from sqlalchemy.orm import selectinload

from voice_safety.audit.service import AuditOrchestrator
from voice_safety.database.models import AuditOutcome, AuditRun, Call, CallStatus
from voice_safety.database.repositories import append_event
from voice_safety.database.session import session_scope
from voice_safety.workers.celery_app import celery_app


class AuditTask(Task):
    def on_failure(self, exc, task_id, args, kwargs, einfo):
        call_pk = args[0] if len(args) > 0 else None
        audit_id = args[1] if len(args) > 1 else None
        with session_scope() as db:
            if audit_id:
                run = db.get(AuditRun, audit_id)
                if run is not None and run.status != CallStatus.COMPLETED:
                    run.status = CallStatus.FAILED
                    run.outcome = AuditOutcome.FAILED
                    run.error_message = f"dead_letter: {exc}"[:500]
                    run.completed_at = datetime.now(timezone.utc)
            if call_pk:
                call = db.get(Call, call_pk)
                if call is not None and call.status != CallStatus.COMPLETED:
                    call.status = CallStatus.FAILED
            append_event(
                db,
                call_pk=call_pk if call_pk and db.get(Call, call_pk) is not None else None,
                event_type="worker.dead_letter",
                payload=json.dumps({"task_id": task_id, "audit_id": audit_id, "error": str(exc)[:300]}),
            )


@celery_app.task(
    bind=True,
    base=AuditTask,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    name="voice_safety.process_audit",
)
def process_audit(self, call_pk: str, audit_id: str) -> str:
    with session_scope() as db:
        call = db.query(Call).options(selectinload(Call.messages)).filter(Call.id == call_pk).one()
        run = db.get(AuditRun, audit_id)
        if run is None:
            raise RuntimeError("audit run missing")
        if run.status == CallStatus.COMPLETED:
            return "already_completed"
        AuditOrchestrator(db).run(call, run)
        return run.status.value
