from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from voice_safety.api.auth import Role, require_roles
from voice_safety.api.dependencies import db_session
from voice_safety.api.schemas import PolicyUpdate
from voice_safety.database.models import Policy
from voice_safety.database.repositories import PolicyRepository, append_event

router = APIRouter(prefix="/api/v1", tags=["policies"])


@router.get("/policies")
def list_policies(
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.REVIEWER, Role.ADMIN, Role.INGEST)),
) -> dict:
    rows = list(db.execute(select(Policy).options(selectinload(Policy.versions)).order_by(Policy.id)).scalars())
    items = []
    for p in rows:
        current = next((v for v in p.versions if v.version == p.current_version), None)
        items.append(
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "severity": p.default_severity.value,
                "version": p.current_version,
                "enabled": p.enabled,
                "mandatory": p.mandatory,
                "detection_conditions": current.detection_conditions if current else "",
                "evidence_requirements": current.evidence_requirements if current else "",
            }
        )
    return {"items": items}


@router.patch("/policies/{policy_id}")
def update_policy(
    policy_id: str,
    body: PolicyUpdate,
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.ADMIN)),
) -> dict:
    policy = PolicyRepository(db).get(policy_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="policy not found")
    policy.enabled = body.enabled
    append_event(db, call_pk=None, event_type="policy.updated", payload=f"{policy_id}:enabled={body.enabled}")
    db.commit()
    return {"id": policy.id, "enabled": policy.enabled, "version": policy.current_version}
