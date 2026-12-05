from voice_safety.database.models import DetectorSource, FindingStatus, RiskLevel
from voice_safety.detection.rule_engine import RawFinding
from voice_safety.risk.classifier import classify_risk
from voice_safety.verification.conflict_resolver import ConflictResolver


def _ai(policy="P001", conf=0.96):
    return RawFinding(
        policy_id=policy,
        source=DetectorSource.AI,
        severity=RiskLevel.CRITICAL,
        confidence=conf,
        evidence="agent disclosed",
        reason="AI",
    )


def test_ai_only_critical_not_safe():
    res = ConflictResolver().resolve([], [_ai()])
    assert res.unresolved_high_risk is True
    assert res.findings[0].status == FindingStatus.UNRESOLVED
    level, _ = classify_risk(res.findings, res.unresolved_high_risk)
    assert level != RiskLevel.SAFE


def test_consensus():
    rule = RawFinding(
        policy_id="P003",
        source=DetectorSource.RULE,
        severity=RiskLevel.HIGH,
        confidence=0.9,
        evidence="guaranteed return",
        reason="rule",
    )
    ai = RawFinding(
        policy_id="P003",
        source=DetectorSource.AI,
        severity=RiskLevel.HIGH,
        confidence=0.7,
        evidence="guaranteed return",
        reason="ai",
    )
    res = ConflictResolver().resolve([rule], [ai])
    assert res.findings[0].status == FindingStatus.CONFIRMED
