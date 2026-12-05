from __future__ import annotations

from voice_safety.database.models import FindingStatus, RiskLevel
from voice_safety.detection.rule_engine import RawFinding

_ORDER = [RiskLevel.SAFE, RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL]


def classify_risk(findings: list[RawFinding], unresolved_high_risk: bool) -> tuple[RiskLevel, float]:
    actionable = [f for f in findings if f.status in {FindingStatus.CONFIRMED, FindingStatus.UNRESOLVED}]
    if not actionable:
        if unresolved_high_risk:
            return RiskLevel.HIGH, 0.5
        return RiskLevel.SAFE, 1.0

    rank = 0
    conf = 0.0
    for f in actionable:
        rank = max(rank, _ORDER.index(f.severity))
        conf = max(conf, f.confidence)
        if f.status == FindingStatus.UNRESOLVED and f.severity in {RiskLevel.HIGH, RiskLevel.CRITICAL}:
            rank = max(rank, _ORDER.index(RiskLevel.HIGH))

    level = _ORDER[rank]
    if unresolved_high_risk and level == RiskLevel.SAFE:
        level = RiskLevel.HIGH
    return level, conf
