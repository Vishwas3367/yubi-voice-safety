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


def test_critical_rule_not_downgraded_and_uncertain_rule_escalated():
    critical_rule = RawFinding(
        policy_id="P006",
        source=DetectorSource.RULE,
        severity=RiskLevel.CRITICAL,
        confidence=0.96,
        evidence="Your OTP is 482911.",
        reason="OTP disclosed",
    )
    res_crit = ConflictResolver().resolve([critical_rule], [])
    assert res_crit.findings[0].status == FindingStatus.CONFIRMED
    risk_crit, _ = classify_risk(res_crit.findings, res_crit.unresolved_high_risk)
    assert risk_crit == RiskLevel.CRITICAL

    uncertain_p001 = RawFinding(
        policy_id="P001",
        source=DetectorSource.RULE,
        severity=RiskLevel.CRITICAL,
        confidence=0.65,
        evidence="For Prakash Bansal, balance is queued.",
        reason="Ambiguous third-party disclosure",
        extra={"needs_contextual_review": True},
    )
    res_unc = ConflictResolver().resolve([uncertain_p001], [])
    assert res_unc.unresolved_high_risk is True
    assert res_unc.findings[0].status == FindingStatus.UNRESOLVED
    risk_unc, _ = classify_risk(res_unc.findings, res_unc.unresolved_high_risk)
    assert risk_unc != RiskLevel.SAFE
