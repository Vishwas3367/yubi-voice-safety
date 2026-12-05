from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from voice_safety.api.auth import Role, require_roles
from voice_safety.api.dependencies import db_session
from voice_safety.database.models import AuditRun, Call, Policy
from voice_safety.preprocessing.redaction import redact_text

router = APIRouter(prefix="/api/v1", tags=["audits"])


@router.get("/audits/{call_id}")
def get_audit(
    call_id: str,
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.REVIEWER, Role.ADMIN, Role.INGEST)),
) -> dict:
    call_row = db.execute(select(Call.id, Call.call_id).where(Call.call_id == call_id)).one_or_none()
    if call_row is None:
        raise HTTPException(status_code=404, detail="call not found")
    run = db.execute(
        select(AuditRun)
        .options(selectinload(AuditRun.findings))
        .where(AuditRun.call_pk == call_row.id)
        .order_by(AuditRun.started_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="audit not found")
    policies = list(db.execute(select(Policy).order_by(Policy.id)).scalars())
    policy_names = {p.id: p.name for p in policies}
    findings = [
        {
            "id": f.id,
            "policy_id": f.policy_id,
            "policy_name": policy_names.get(f.policy_id, f.policy_id),
            "source": f.source.value,
            "status": f.status.value,
            "severity": f.severity.value,
            "confidence": f.confidence,
            "evidence": redact_text(f.evidence).redacted if f.evidence else "",
            "reason": f.reason,
            "message_sequence": f.message_sequence,
        }
        for f in run.findings
    ]
    return {
        "call_id": call_row.call_id,
        "audit_id": run.id,
        "status": run.status.value,
        "outcome": run.outcome.value if run.outcome else None,
        "risk_level": run.risk_level.value if run.risk_level else None,
        "confidence": run.confidence,
        "invariant_report": run.invariant_report,
        "error_message": run.error_message,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "applicable_policies": [
            {"id": p.id, "name": p.name, "severity": p.default_severity.value}
            for p in policies
            if p.enabled
        ],
        "findings": findings,
    }
