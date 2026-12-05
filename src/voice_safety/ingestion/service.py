from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from voice_safety.api.schemas import CallIngest
from voice_safety.database.models import AuditRun, Call, CallStatus, ConversationMessage, SpeakerRole
from voice_safety.database.repositories import CallRepository, append_event
from voice_safety.ingestion.validators import payload_hash
from voice_safety.preprocessing.normalizer import normalize_conversation


class IngestionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.calls = CallRepository(db)

    def _handle_existing(self, existing: Call, digest: str) -> tuple[Call, AuditRun, bool]:
        if existing.payload_hash != digest:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="call_id already exists with a different payload",
            )
        run = existing.audit_runs[-1] if existing.audit_runs else None
        if run is None:
            run = AuditRun(call_pk=existing.id, status=existing.status)
            self.db.add(run)
            self.db.flush()

        # Allow safe recovery when a previous attempt failed solely due to broker enqueue failure.
        if (
            existing.status == CallStatus.FAILED
            and run.status == CallStatus.FAILED
            and (run.error_message or "").startswith("enqueue_failed:")
        ):
            claimed = self.db.execute(
                update(Call)
                .where(Call.id == existing.id, Call.status == CallStatus.FAILED)
                .values(status=CallStatus.RECEIVED)
            )
            if claimed.rowcount == 1:
                existing.status = CallStatus.RECEIVED
                run.status = CallStatus.RECEIVED
                run.outcome = None
                run.error_message = None
                run.completed_at = None
                event = append_event(self.db, call_pk=existing.id, event_type="audit.enqueue_retried")
                self.db.flush()
                run._ingest_event_id = event.id  # type: ignore[attr-defined]
                return existing, run, False
            self.db.refresh(existing)
            self.db.refresh(run)

        return existing, run, True

    def ingest(self, payload: CallIngest, *, idempotency_key: str | None = None) -> tuple[Call, AuditRun, bool]:
        digest = payload_hash(payload)
        existing = self.calls.get_by_call_id(payload.call_id)
        if existing is not None:
            return self._handle_existing(existing, digest)

        try:
            with self.db.begin_nested():
                self.calls.ensure_agent(payload.agent_id)
                call = Call(
                    call_id=payload.call_id,
                    agent_id=payload.agent_id,
                    customer_id=payload.customer_id,
                    occurred_at=payload.timestamp,
                    status=CallStatus.RECEIVED,
                    payload_hash=digest,
                    idempotency_key=idempotency_key,
                )
                self.db.add(call)
                self.db.flush()

                for msg in normalize_conversation(payload.conversation):
                    self.db.add(
                        ConversationMessage(
                            call_pk=call.id,
                            sequence=msg["sequence"],
                            speaker=SpeakerRole(msg["speaker"]),
                            original_text=msg["original_text"],
                            normalized_text=msg["normalized_text"],
                            redacted_text=msg["redacted_text"],
                            contains_pii=msg["contains_pii"],
                        )
                    )

                run = AuditRun(call_pk=call.id, status=CallStatus.RECEIVED)
                self.db.add(run)
                event = append_event(self.db, call_pk=call.id, event_type="call.ingested")
                self.db.flush()
                run._ingest_event_id = event.id  # type: ignore[attr-defined]
                return call, run, False
        except IntegrityError:
            self.db.expire_all()
            winner = self.calls.get_by_call_id(payload.call_id)
            if winner is None:
                raise
            return self._handle_existing(winner, digest)
