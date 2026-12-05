from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from voice_safety.database.models import (
    FindingStatus,
    Incident,
    IncidentStatus,
    RiskLevel,
)
from voice_safety.database.repositories import IncidentRepository, append_event
from voice_safety.detection.rule_engine import RawFinding


class IncidentManager:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = IncidentRepository(db)

    def open_from_findings(self, *, call_pk: str, findings: list[RawFinding]) -> list[Incident]:
        created: list[Incident] = []
        pending_policies = {
            obj.policy_id
            for obj in self.db.new
            if isinstance(obj, Incident) and obj.call_pk == call_pk
        }
        for finding in findings:
            if finding.status not in {FindingStatus.CONFIRMED, FindingStatus.UNRESOLVED}:
                continue
            if finding.severity == RiskLevel.SAFE:
                continue
            if finding.policy_id in pending_policies:
                continue
            existing = self.repo.existing(call_pk, finding.policy_id)
            if existing is not None:
                pending_policies.add(finding.policy_id)
                continue
            status = IncidentStatus.ESCALATED if finding.severity == RiskLevel.CRITICAL else IncidentStatus.OPEN
            if finding.status == FindingStatus.UNRESOLVED:
                status = IncidentStatus.UNDER_REVIEW
            try:
                with self.db.begin_nested():
                    incident = Incident(
                        call_pk=call_pk,
                        policy_id=finding.policy_id,
                        severity=finding.severity,
                        status=status,
                        summary=finding.reason,
                    )
                    self.db.add(incident)
                    self.db.flush()
            except IntegrityError:
                pending_policies.add(finding.policy_id)
                continue
            pending_policies.add(finding.policy_id)
            created.append(incident)
            append_event(
                self.db,
                call_pk=call_pk,
                event_type="incident.opened",
                payload=finding.policy_id,
            )
        self.db.flush()
        return created
