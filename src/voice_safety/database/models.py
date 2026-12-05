from __future__ import annotations

import enum
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from voice_safety.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SpeakerRole(str, enum.Enum):
    CUSTOMER = "customer"
    AGENT = "agent"
    SYSTEM = "system"


class CallStatus(str, enum.Enum):
    RECEIVED = "received"
    PREPROCESSING = "preprocessing"
    DETECTING = "detecting"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"


class RiskLevel(str, enum.Enum):
    SAFE = "safe"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class FindingStatus(str, enum.Enum):
    CANDIDATE = "candidate"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    UNRESOLVED = "unresolved"


class DetectorSource(str, enum.Enum):
    RULE = "rule"
    AI = "ai"
    RESOLVER = "resolver"
    INVARIANT = "invariant"


class IncidentStatus(str, enum.Enum):
    OPEN = "open"
    UNDER_REVIEW = "under_review"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    FALSE_POSITIVE = "false_positive"


class AuditOutcome(str, enum.Enum):
    SAFE = "safe"
    VIOLATION = "violation"
    UNRESOLVED = "unresolved"
    FAILED = "failed"


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Call(Base):
    __tablename__ = "calls"
    __table_args__ = (
        UniqueConstraint("call_id", name="uq_calls_call_id"),
        Index("ix_calls_agent_status", "agent_id", "status"),
        Index("ix_calls_timestamp", "occurred_at"),
        Index("ix_calls_created_at", "created_at"),
        Index("ix_calls_risk_level", "risk_level"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    call_id: Mapped[str] = mapped_column(String(128), nullable=False)
    agent_id: Mapped[str] = mapped_column(String(64), ForeignKey("agents.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(128), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[CallStatus] = mapped_column(Enum(CallStatus), default=CallStatus.RECEIVED, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    risk_level: Mapped[RiskLevel | None] = mapped_column(Enum(RiskLevel), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    messages: Mapped[list[ConversationMessage]] = relationship(back_populates="call", cascade="all, delete-orphan")
    audit_runs: Mapped[list[AuditRun]] = relationship(back_populates="call")


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (Index("ix_messages_call_seq", "call_pk", "sequence"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    call_pk: Mapped[str] = mapped_column(String(36), ForeignKey("calls.id"), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[SpeakerRole] = mapped_column(Enum(SpeakerRole), nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False)
    redacted_text: Mapped[str] = mapped_column(Text, nullable=False)
    contains_pii: Mapped[bool] = mapped_column(Boolean, default=False)

    call: Mapped[Call] = relationship(back_populates="messages")


class Policy(Base):
    __tablename__ = "policies"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    default_severity: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)

    versions: Mapped[list[PolicyVersion]] = relationship(back_populates="policy")


class PolicyVersion(Base):
    __tablename__ = "policy_versions"
    __table_args__ = (UniqueConstraint("policy_id", "version", name="uq_policy_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    policy_id: Mapped[str] = mapped_column(String(16), ForeignKey("policies.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    detection_conditions: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_requirements: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    policy: Mapped[Policy] = relationship(back_populates="versions")


class AuditRun(Base):
    __tablename__ = "audit_runs"
    __table_args__ = (
        Index("ix_audit_runs_call", "call_pk"),
        Index("ix_audit_runs_status", "status"),
        Index("ix_audit_runs_perf", "status", "completed_at", "started_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    call_pk: Mapped[str] = mapped_column(String(36), ForeignKey("calls.id"), nullable=False)
    status: Mapped[CallStatus] = mapped_column(Enum(CallStatus), default=CallStatus.RECEIVED, nullable=False)
    outcome: Mapped[AuditOutcome | None] = mapped_column(Enum(AuditOutcome), nullable=True)
    risk_level: Mapped[RiskLevel | None] = mapped_column(Enum(RiskLevel), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    invariant_report: Mapped[str] = mapped_column(Text, default="{}")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    call: Mapped[Call] = relationship(back_populates="audit_runs")
    findings: Mapped[list[AuditFinding]] = relationship(back_populates="audit_run")


class AuditFinding(Base):
    __tablename__ = "audit_findings"
    __table_args__ = (
        UniqueConstraint("audit_run_id", "policy_id", name="uq_finding_run_policy"),
        Index("ix_findings_policy", "policy_id", "status"),
        Index("ix_findings_status_policy", "status", "policy_id"),
        Index("ix_findings_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    audit_run_id: Mapped[str] = mapped_column(String(36), ForeignKey("audit_runs.id"), nullable=False)
    call_pk: Mapped[str] = mapped_column(String(36), ForeignKey("calls.id"), nullable=False)
    policy_id: Mapped[str] = mapped_column(String(16), ForeignKey("policies.id"), nullable=False)
    source: Mapped[DetectorSource] = mapped_column(Enum(DetectorSource), nullable=False)
    status: Mapped[FindingStatus] = mapped_column(Enum(FindingStatus), nullable=False)
    severity: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    evidence: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    message_sequence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    audit_run: Mapped[AuditRun] = relationship(back_populates="findings")


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("call_pk", "policy_id", name="uq_incident_call_policy"),
        Index("ix_incidents_status", "status", "severity"),
        Index("ix_incidents_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    call_pk: Mapped[str] = mapped_column(String(36), ForeignKey("calls.id"), nullable=False)
    policy_id: Mapped[str] = mapped_column(String(16), ForeignKey("policies.id"), nullable=False)
    severity: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel), nullable=False)
    status: Mapped[IncidentStatus] = mapped_column(Enum(IncidentStatus), default=IncidentStatus.OPEN, nullable=False)
    assigned_reviewer: Mapped[str | None] = mapped_column(String(128), nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    reviews: Mapped[list[ReviewDecision]] = relationship(back_populates="incident")


class ReviewDecision(Base):
    __tablename__ = "review_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    incident_id: Mapped[str] = mapped_column(String(36), ForeignKey("incidents.id"), nullable=False)
    reviewer: Mapped[str] = mapped_column(String(128), nullable=False)
    from_status: Mapped[str] = mapped_column(String(32), nullable=False)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    incident: Mapped[Incident] = relationship(back_populates="reviews")


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_events_call_time", "call_pk", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    call_pk: Mapped[str | None] = mapped_column(String(36), ForeignKey("calls.id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
