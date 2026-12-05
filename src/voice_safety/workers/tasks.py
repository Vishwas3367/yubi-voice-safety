from __future__ import annotations

from datetime import datetime, timezone
import json
import logging

from celery import Task
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from voice_safety.audit.service import AuditOrchestrator
from voice_safety.core.logging import RedactingFilter
from voice_safety.database.models import AuditOutcome, AuditRun, Call, CallStatus
from voice_safety.database.repositories import append_event
from voice_safety.database.session import session_scope
from voice_safety.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
if not any(isinstance(f, RedactingFilter) for f in logger.filters):
    logger.addFilter(RedactingFilter())


class AuditTask(Task):
    def on_failure(self, exc, task_id, args, kwargs, einfo):
        call_pk = args[0] if len(args) > 0 else None
        audit_id = args[1] if len(args) > 1 else None
        logger.error(
            "Terminal worker failure task_id=%s call_pk=%s audit_id=%s error=%s",
            task_id,
            call_pk,
            audit_id,
            str(exc)[:200],
        )
        try:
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
        except Exception:  # noqa: BLE001
            logger.exception("Failed to persist worker.dead_letter for task_id=%s audit_id=%s", task_id, audit_id)


@celery_app.task(
    bind=True,
    base=AuditTask,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    name="voice_safety.process_audit",
)
def process_audit(self, call_pk: str, audit_id: str) -> str:
    task_id = getattr(self.request, "id", None)
    retries = int(getattr(self.request, "retries", 0) or 0)
    max_retries = int(getattr(self, "max_retries", 3) or 3)
    call_id_for_log = call_pk

    try:
        with session_scope() as db:
            stmt = select(AuditRun).where(AuditRun.id == audit_id).execution_options(populate_existing=True)
            if db.bind is not None and db.bind.dialect.name == "postgresql":
                stmt = stmt.with_for_update()
            run = db.execute(stmt).scalar_one_or_none()
            if run is None:
                raise RuntimeError("audit run missing")
            if run.status == CallStatus.COMPLETED:
                logger.info(
                    "Skipping already completed audit task_id=%s call_pk=%s audit_id=%s",
                    task_id,
                    call_pk,
                    audit_id,
                )
                return "already_completed"
            if run.status == CallStatus.FAILED:
                logger.info(
                    "Skipping already failed audit task_id=%s call_pk=%s audit_id=%s",
                    task_id,
                    call_pk,
                    audit_id,
                )
                return "already_failed"

            call = db.execute(
                select(Call).options(selectinload(Call.messages)).where(Call.id == call_pk)
            ).scalar_one()
            call_id_for_log = call.call_id
            logger.info(
                "Starting audit task_id=%s call_id=%s audit_id=%s retry=%s/%s",
                task_id,
                call_id_for_log,
                audit_id,
                retries,
                max_retries,
            )
            AuditOrchestrator(db).run(call, run, raise_on_error=True)
            logger.info(
                "Completed audit task_id=%s call_id=%s audit_id=%s status=%s outcome=%s",
                task_id,
                call_id_for_log,
                audit_id,
                run.status.value,
                run.outcome.value if run.outcome else None,
            )
            return run.status.value
    except Exception as exc:
        logger.warning(
            "Audit attempt failed task_id=%s call_id=%s audit_id=%s retry=%s/%s error=%s",
            task_id,
            call_id_for_log,
            audit_id,
            retries,
            max_retries,
            str(exc)[:200],
        )
        if retries < max_retries:
            try:
                with session_scope() as err_db:
                    valid_call = call_pk if err_db.get(Call, call_pk) is not None else None
                    append_event(
                        err_db,
                        call_pk=valid_call,
                        event_type="audit.retrying",
                        payload=json.dumps(
                            {
                                "task_id": task_id,
                                "audit_id": audit_id,
                                "retry": retries + 1,
                                "max_retries": max_retries,
                                "error": str(exc)[:200],
                            }
                        ),
                    )
            except Exception:  # noqa: BLE001
                logger.exception("Failed to log audit.retrying event for audit_id=%s", audit_id)
        raise
