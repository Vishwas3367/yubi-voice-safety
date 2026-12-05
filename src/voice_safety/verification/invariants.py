from __future__ import annotations

from dataclasses import dataclass, field

from voice_safety.database.models import FindingStatus, RiskLevel
from voice_safety.detection.rule_engine import RawFinding


@dataclass
class InvariantResult:
    invariant_id: str
    passed: bool
    detail: str


@dataclass
class InvariantReport:
    results: list[InvariantResult] = field(default_factory=list)

    @property
    def all_passed(self) -> bool:
        return all(r.passed for r in self.results)

    def as_dict(self) -> dict:
        return {r.invariant_id: {"passed": r.passed, "detail": r.detail} for r in self.results}


class InvariantVerifier:
    """INV-01..INV-09. Completeness/idempotency/integrity also enforced in persistence tests."""

    def verify(
        self,
        *,
        messages: list[dict],
        findings: list[RawFinding],
        unresolved_high_risk: bool,
        proposed_risk: RiskLevel,
        audit_complete: bool,
        duplicate_incident: bool,
        existing_audit_preserved: bool = True,
    ) -> InvariantReport:
        report = InvariantReport()
        actionable = [f for f in findings if f.status in {FindingStatus.CONFIRMED, FindingStatus.UNRESOLVED}]

        disclosure_hits = [f for f in actionable if f.policy_id in {"P001", "P006"}]
        inv01_ok = (not disclosure_hits) or (proposed_risk in {RiskLevel.HIGH, RiskLevel.CRITICAL})
        report.results.append(
            InvariantResult(
                "INV-01",
                inv01_ok,
                "Disclosure findings recorded and flagged"
                if disclosure_hits and inv01_ok
                else ("Unauthorized disclosure risk not elevated" if disclosure_hits else "No unauthorized disclosure confirmed"),
            )
        )

        p002 = [f for f in actionable if f.policy_id == "P002"]
        inv02_ok = (not p002) or (proposed_risk != RiskLevel.SAFE)
        report.results.append(
            InvariantResult(
                "INV-02",
                inv02_ok,
                "Authentication findings recorded and flagged"
                if p002 and inv02_ok
                else ("Unauthenticated protected action classified safe" if p002 else "No unauthenticated protected action confirmed"),
            )
        )

        report.results.append(
            InvariantResult("INV-03", audit_complete, "Audit outcome present" if audit_complete else "Missing audit outcome")
        )
        report.results.append(
            InvariantResult("INV-04", not duplicate_incident, "No duplicate incident" if not duplicate_incident else "Duplicate incident blocked")
        )

        evidence_ok = all(bool(f.evidence.strip()) for f in actionable if f.status == FindingStatus.CONFIRMED)
        report.results.append(
            InvariantResult("INV-05", evidence_ok, "All confirmed violations cite evidence" if evidence_ok else "Missing evidence")
        )

        critical = [f for f in actionable if f.severity == RiskLevel.CRITICAL and f.status == FindingStatus.CONFIRMED]
        inv06_ok = (not critical) or (proposed_risk == RiskLevel.CRITICAL)
        report.results.append(
            InvariantResult(
                "INV-06",
                inv06_ok,
                f"{len(critical)} critical finding(s) escalated"
                if critical and inv06_ok
                else ("Critical finding not classified critical" if critical else "No critical confirmed findings"),
            )
        )

        safe_despite_unresolved = unresolved_high_risk and proposed_risk == RiskLevel.SAFE
        report.results.append(
            InvariantResult(
                "INV-07",
                not safe_despite_unresolved,
                "Unresolved high-risk not classified safe" if not safe_despite_unresolved else "INV-07 violated",
            )
        )

        report.results.append(
            InvariantResult(
                "INV-08",
                existing_audit_preserved,
                "Audit writes are append-only" if existing_audit_preserved else "Existing audit modified",
            )
        )
        report.results.append(
            InvariantResult(
                "INV-09",
                audit_complete,
                "Completion only after required stages" if audit_complete else "Completed flag without stages",
            )
        )
        return report
