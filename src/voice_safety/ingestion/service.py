from __future__ import annotations

from fastapi import HTTPException, status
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

    def ingest(self, payload: CallIngest, *, idempotency_key: str | None = None) -> tuple[Call, AuditRun, bool]:
        digest = payload_hash(payload)
        existing = self.calls.get_by_call_id(payload.call_id)
        if existing is not None:
            if existing.payload_hash == digest:
                run = existing.audit_runs[-1] if existing.audit_runs else None
                if run is None:
                    run = AuditRun(call_pk=existing.id, status=existing.status)
                    self.db.add(run)
                    self.db.flush()
                return existing, run, True
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="call_id already exists with a different payload",
            )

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
