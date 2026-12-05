from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from voice_safety.api.auth import Role, require_roles
from voice_safety.api.dependencies import db_session
from voice_safety.api.schemas import IncidentUpdate
from voice_safety.database.models import Call, Incident, IncidentStatus, Policy, ReviewDecision
from voice_safety.database.repositories import IncidentRepository, append_event

router = APIRouter(prefix="/api/v1", tags=["incidents"])


@router.get("/incidents")
def list_incidents(
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.REVIEWER, Role.ADMIN)),
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict:
    from voice_safety.database.models import Incident

    stmt = (
        select(Incident, Call.call_id, Policy.name)
        .join(Call, Call.id == Incident.call_pk)
        .join(Policy, Policy.id == Incident.policy_id)
        .order_by(Incident.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if status:
        try:
            stmt = stmt.where(Incident.status == IncidentStatus(status))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="invalid status filter") from exc
    items = [
        {
            "id": inc.id,
            "severity": inc.severity.value,
            "policy_id": inc.policy_id,
            "policy_name": policy_name,
            "call_id": call_id,
            "status": inc.status.value,
            "assigned_reviewer": inc.assigned_reviewer,
            "summary": inc.summary,
            "created_at": inc.created_at.isoformat(),
            "updated_at": inc.updated_at.isoformat() if inc.updated_at else inc.created_at.isoformat(),
        }
        for inc, call_id, policy_name in db.execute(stmt).all()
    ]
    return {"items": items, "limit": limit, "offset": offset}


@router.get("/incidents/{incident_id}")
def get_incident(
    incident_id: str,
    db: Session = Depends(db_session),
    _: Role = Depends(require_roles(Role.REVIEWER, Role.ADMIN)),
) -> dict:
    inc = IncidentRepository(db).get(incident_id)
    if inc is None:
        raise HTTPException(status_code=404, detail="incident not found")
    call = db.get(Call, inc.call_pk)
    policy = db.get(Policy, inc.policy_id)
    return {
        "id": inc.id,
        "severity": inc.severity.value,
        "policy_id": inc.policy_id,
        "policy_name": policy.name if policy else inc.policy_id,
        "call_id": call.call_id if call else None,
        "status": inc.status.value,
        "assigned_reviewer": inc.assigned_reviewer,
        "summary": inc.summary,
        "created_at": inc.created_at.isoformat(),
        "updated_at": inc.updated_at.isoformat() if inc.updated_at else inc.created_at.isoformat(),
        "reviews": [
            {
                "id": r.id,
                "reviewer": r.reviewer,
                "from_status": r.from_status,
                "to_status": r.to_status,
                "notes": r.notes,
                "created_at": r.created_at.isoformat(),
            }
            for r in sorted(inc.reviews, key=lambda x: x.created_at)
        ],
    }


@router.patch("/incidents/{incident_id}")
def update_incident(
    incident_id: str,
    body: IncidentUpdate,
    db: Session = Depends(db_session),
    role: Role = Depends(require_roles(Role.REVIEWER, Role.ADMIN)),
) -> dict:
    stmt = select(Incident).where(Incident.id == incident_id)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    incident = db.execute(stmt).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="incident not found")
    try:
        new_status = IncidentStatus(body.status)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="invalid status") from exc
    previous = incident.status.value
    incident.status = new_status
    if body.assigned_reviewer:
        incident.assigned_reviewer = body.assigned_reviewer
    incident.updated_at = datetime.now(timezone.utc)
    db.add(
        ReviewDecision(
            incident_id=incident.id,
            reviewer=body.assigned_reviewer or role.value,
            from_status=previous,
            to_status=new_status.value,
            notes=body.notes,
        )
    )
    append_event(db, call_pk=incident.call_pk, event_type="incident.reviewed", payload=new_status.value)
    db.commit()
    return {"id": incident.id, "status": incident.status.value}
