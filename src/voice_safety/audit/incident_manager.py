from __future__ import annotations

from voice_safety.database.models import (
    FindingStatus,
    Incident,
    IncidentStatus,
    RiskLevel,
)
from voice_safety.database.repositories import IncidentRepository, append_event
from voice_safety.detection.rule_engine import RawFinding
from sqlalchemy.orm import Session


class IncidentManager:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = IncidentRepository(db)

    def open_from_findings(self, *, call_pk: str, findings: list[RawFinding]) -> list[Incident]:
        created: list[Incident] = []
        for finding in findings:
            if finding.status not in {FindingStatus.CONFIRMED, FindingStatus.UNRESOLVED}:
                continue
            if finding.severity == RiskLevel.SAFE:
                continue
            existing = self.repo.existing(call_pk, finding.policy_id)
            if existing is not None:
                continue
            status = IncidentStatus.ESCALATED if finding.severity == RiskLevel.CRITICAL else IncidentStatus.OPEN
            if finding.status == FindingStatus.UNRESOLVED:
                status = IncidentStatus.UNDER_REVIEW
            incident = Incident(
                call_pk=call_pk,
                policy_id=finding.policy_id,
                severity=finding.severity,
                status=status,
                summary=finding.reason,
            )
            self.db.add(incident)
            created.append(incident)
            append_event(
                self.db,
                call_pk=call_pk,
                event_type="incident.opened",
                payload=finding.policy_id,
            )
        self.db.flush()
        return created
