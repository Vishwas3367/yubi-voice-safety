from __future__ import annotations

from dataclasses import dataclass

from voice_safety.database.models import DetectorSource, FindingStatus, RiskLevel
from voice_safety.detection.policy_registry import POLICY_CATALOG
from voice_safety.detection.rule_engine import RawFinding

MANDATORY_CRITICAL = {"P001", "P006"}
HIGH_PRIORITY = {"P001", "P002", "P005", "P006"}


@dataclass
class Resolution:
    findings: list[RawFinding]
    unresolved_high_risk: bool
    notes: list[str]


class ConflictResolver:
    def resolve(self, rule_findings: list[RawFinding], ai_findings: list[RawFinding]) -> Resolution:
        notes: list[str] = []
        by_policy: dict[str, dict[str, RawFinding | None]] = {}
        for f in rule_findings:
            by_policy.setdefault(f.policy_id, {"rule": None, "ai": None})["rule"] = f
        for f in ai_findings:
            by_policy.setdefault(f.policy_id, {"rule": None, "ai": None})["ai"] = f

        merged: list[RawFinding] = []
        unresolved_high = False

        for policy_id, pair in by_policy.items():
            spec = next((p for p in POLICY_CATALOG if p.id == policy_id), None)
            if spec is None:
                continue
            rule_f, ai_f = pair["rule"], pair["ai"]
            if rule_f and ai_f:
                winner = rule_f if rule_f.confidence >= ai_f.confidence else ai_f
                winner.status = FindingStatus.CONFIRMED
                winner.source = DetectorSource.RESOLVER
                winner.reason = f"Both detectors agreed on {policy_id}. {winner.reason}"
                winner.extra = {
                    "rule_confidence": rule_f.confidence,
                    "ai_confidence": ai_f.confidence,
                }
                merged.append(winner)
                notes.append(f"{policy_id}: consensus confirmed")
                continue

            if rule_f and not ai_f:
                if rule_f.extra.get("needs_contextual_review"):
                    rule_f.status = FindingStatus.UNRESOLVED
                    unresolved_high = True
                    notes.append(f"{policy_id}: ambiguous deterministic candidate — flagged unresolved for review")
                    merged.append(rule_f)
                    continue
                rule_f.status = FindingStatus.CONFIRMED
                notes.append(f"{policy_id}: rule-only confirmation (explicit evidence)")
                merged.append(rule_f)
                continue

            if ai_f and not rule_f:
                if policy_id in MANDATORY_CRITICAL or (ai_f.confidence >= 0.8 and policy_id in HIGH_PRIORITY):
                    ai_f.status = FindingStatus.UNRESOLVED
                    unresolved_high = True
                    notes.append(f"{policy_id}: AI-only high-risk disagreement — flagged unresolved, not safe")
                    merged.append(ai_f)
                elif ai_f.confidence >= 0.7:
                    ai_f.status = FindingStatus.UNRESOLVED
                    if spec.default_severity in {RiskLevel.HIGH, RiskLevel.CRITICAL}:
                        unresolved_high = True
                    notes.append(f"{policy_id}: AI-only candidate requires human review")
                    merged.append(ai_f)
                else:
                    ai_f.status = FindingStatus.REJECTED
                    notes.append(f"{policy_id}: low-confidence AI-only finding rejected")
                    merged.append(ai_f)

        return Resolution(findings=merged, unresolved_high_risk=unresolved_high, notes=notes)
