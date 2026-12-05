from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from voice_safety.audit.incident_manager import IncidentManager
from voice_safety.database.models import (
    AuditFinding,
    AuditOutcome,
    AuditRun,
    Call,
    CallStatus,
    FindingStatus,
    RiskLevel,
)
from voice_safety.database.repositories import append_event
from voice_safety.detection.ai_detector import AIContextualDetector
from voice_safety.detection.policy_registry import get_enabled_policy_ids
from voice_safety.detection.rule_engine import RuleEngine
from voice_safety.risk.classifier import classify_risk
from voice_safety.verification.conflict_resolver import ConflictResolver
from voice_safety.verification.invariants import InvariantVerifier

logger = logging.getLogger(__name__)


class AuditOrchestrator:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.rules = RuleEngine()
        self.ai = AIContextualDetector()
        self.resolver = ConflictResolver()
        self.invariants = InvariantVerifier()
        self.incidents = IncidentManager(db)

    def run(self, call: Call, audit_run: AuditRun, *, raise_on_error: bool = False) -> AuditRun:
        if audit_run.status in {CallStatus.COMPLETED, CallStatus.FAILED}:
            # INV-08: Never silently overwrite a terminal audit run.
            return audit_run
        try:
            return self._run(call, audit_run)
        except Exception as exc:
            logger.exception("Audit failed for call_id=%s audit_id=%s", call.call_id, audit_run.id)
            if raise_on_error:
                raise
            if not self.db.is_active:
                self.db.rollback()
                call = self.db.get(Call, call.id) or call
                audit_run = self.db.get(AuditRun, audit_run.id) or audit_run
            call.status = CallStatus.FAILED
            audit_run.status = CallStatus.FAILED
            audit_run.outcome = AuditOutcome.FAILED
            audit_run.error_message = str(exc)[:500]
            audit_run.completed_at = datetime.now(timezone.utc)
            append_event(self.db, call_pk=call.id, event_type="audit.failed", payload=str(exc)[:500])
            self.db.flush()
            return audit_run

    def _run(self, call: Call, audit_run: AuditRun) -> AuditRun:
        messages = [
            {
                "sequence": m.sequence,
                "speaker": m.speaker.value,
                "normalized_text": m.normalized_text,
                "redacted_text": m.redacted_text,
            }
            for m in sorted(call.messages, key=lambda x: x.sequence)
        ]

        call.status = CallStatus.PREPROCESSING
        audit_run.status = CallStatus.PREPROCESSING
        self.db.flush()

        enabled_policies = get_enabled_policy_ids(self.db)

        call.status = CallStatus.DETECTING
        audit_run.status = CallStatus.DETECTING
        rule_findings = self.rules.evaluate(messages, enabled_policies=enabled_policies)
        ai_findings = self.ai.evaluate(messages, enabled_policies=enabled_policies)
        if self.ai.last_error:
            append_event(
                self.db,
                call_pk=call.id,
                event_type="ai.fallback",
                payload=f"{self.ai.last_status}:{self.ai.last_error}",
            )
        resolution = self.resolver.resolve(rule_findings, ai_findings)

        if resolution.notes:
            append_event(
                self.db,
                call_pk=call.id,
                event_type="conflict.resolved",
                payload=json.dumps(
                    {
                        "rule_policies": [f.policy_id for f in rule_findings],
                        "ai_policies": [f.policy_id for f in ai_findings],
                        "notes": resolution.notes,
                    }
                ),
            )

        call.status = CallStatus.VERIFYING
        audit_run.status = CallStatus.VERIFYING
        risk, confidence = classify_risk(resolution.findings, resolution.unresolved_high_risk)

        report = self.invariants.verify(
            messages=messages,
            findings=resolution.findings,
            unresolved_high_risk=resolution.unresolved_high_risk,
            proposed_risk=risk,
            audit_complete=True,
            duplicate_incident=False,
            existing_audit_preserved=True,
        )
        if not report.all_passed and risk == RiskLevel.SAFE:
            risk = RiskLevel.HIGH

        notes_by_policy = {}
        for note in resolution.notes:
            pid = note.split(":", 1)[0].strip()
            notes_by_policy[pid] = note

        existing_finding_policies = set(
            self.db.execute(
                select(AuditFinding.policy_id).where(AuditFinding.audit_run_id == audit_run.id)
            ).scalars()
        )
        for finding in resolution.findings:
            if finding.policy_id in existing_finding_policies:
                continue
            policy_note = notes_by_policy.get(finding.policy_id)
            reason = finding.reason if not policy_note else f"{finding.reason} ({policy_note})"
            try:
                with self.db.begin_nested():
                    self.db.add(
                        AuditFinding(
                            audit_run_id=audit_run.id,
                            call_pk=call.id,
                            policy_id=finding.policy_id,
                            source=finding.source,
                            status=finding.status,
                            severity=finding.severity,
                            confidence=finding.confidence,
                            evidence=finding.evidence,
                            reason=reason,
                            message_sequence=finding.message_sequence,
                        )
                    )
                    self.db.flush()
                    existing_finding_policies.add(finding.policy_id)
            except IntegrityError:
                existing_finding_policies.add(finding.policy_id)

        self.incidents.open_from_findings(call_pk=call.id, findings=resolution.findings)

        confirmed = [f for f in resolution.findings if f.status == FindingStatus.CONFIRMED]
        unresolved = [f for f in resolution.findings if f.status == FindingStatus.UNRESOLVED]
        if confirmed:
            outcome = AuditOutcome.VIOLATION
        elif unresolved:
            outcome = AuditOutcome.UNRESOLVED
        else:
            outcome = AuditOutcome.SAFE

        call.risk_level = risk
        call.status = CallStatus.COMPLETED
        audit_run.status = CallStatus.COMPLETED
        audit_run.outcome = outcome
        audit_run.risk_level = risk
        audit_run.confidence = confidence
        audit_run.invariant_report = json.dumps(report.as_dict())
        audit_run.completed_at = datetime.now(timezone.utc)
        append_event(self.db, call_pk=call.id, event_type="audit.completed", payload=outcome.value)
        self.db.flush()
        return audit_run
