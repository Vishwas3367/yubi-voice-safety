from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from voice_safety.api.auth import Role, require_roles
from voice_safety.api.dependencies import db_session
from voice_safety.database.models import Call, Policy
from voice_safety.database.repositories import FindingRepository
from voice_safety.preprocessing.redaction import redact_text

router = APIRouter(prefix="/api/v1", tags=["findings"])


@router.get("/findings")
def list_findings(
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.REVIEWER, Role.ADMIN)),
    policy_id: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict:
    try:
        rows = FindingRepository(db).query(
            policy_id=policy_id, severity=severity, status=status, limit=limit, offset=offset
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="invalid filter value") from exc

    policy_names = {p.id: p.name for p in db.execute(select(Policy)).scalars()}
    call_pks = {f.call_pk for f in rows}
    call_ids = {}
    if call_pks:
        call_ids = {
            c.id: c.call_id for c in db.execute(select(Call).where(Call.id.in_(call_pks))).scalars()
        }

    return {
        "items": [
            {
                "id": f.id,
                "policy_id": f.policy_id,
                "policy_name": policy_names.get(f.policy_id, f.policy_id),
                "severity": f.severity.value,
                "confidence": f.confidence,
                "evidence": redact_text(f.evidence).redacted if f.evidence else "",
                "source": f.source.value,
                "status": f.status.value,
                "reason": f.reason,
                "call_pk": f.call_pk,
                "call_id": call_ids.get(f.call_pk),
                "message_sequence": f.message_sequence,
            }
            for f in rows
        ],
        "limit": limit,
        "offset": offset,
    }
