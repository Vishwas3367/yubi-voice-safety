from __future__ import annotations

from datetime import timezone
from uuid import uuid4

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from voice_safety.database.models import (
    Agent,
    AuditEvent,
    AuditFinding,
    AuditRun,
    Call,
    CallStatus,
    FindingStatus,
    Incident,
    IncidentStatus,
    Policy,
    RiskLevel,
)

_VIOLATION_RISKS = (RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL)
_PENDING_INCIDENT_STATUSES = (IncidentStatus.OPEN, IncidentStatus.UNDER_REVIEW, IncidentStatus.ESCALATED)
_IN_PROGRESS_RUN_STATUSES = (
    CallStatus.RECEIVED,
    CallStatus.PREPROCESSING,
    CallStatus.DETECTING,
    CallStatus.VERIFYING,
)


class CallRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_call_id(self, call_id: str) -> Call | None:
        return self.db.execute(
            select(Call)
            .options(selectinload(Call.messages), selectinload(Call.audit_runs))
            .where(Call.call_id == call_id)
        ).scalar_one_or_none()

    def get(self, pk: str) -> Call | None:
        return self.db.get(Call, pk)

    def list(
        self,
        limit: int,
        offset: int,
        agent_id: str | None = None,
        status: str | None = None,
        risk_level: str | None = None,
    ) -> list[Call]:
        stmt = select(Call).order_by(Call.created_at.desc()).limit(limit).offset(offset)
        if agent_id:
            stmt = stmt.where(Call.agent_id == agent_id)
        if status:
            stmt = stmt.where(Call.status == CallStatus(status))
        if risk_level:
            stmt = stmt.where(Call.risk_level == RiskLevel(risk_level))
        return list(self.db.execute(stmt).scalars())

    def ensure_agent(self, agent_id: str) -> Agent:
        agent = self.db.get(Agent, agent_id)
        if agent is not None:
            return agent
        if self.db.bind is not None and self.db.bind.dialect.name == "postgresql":
            stmt = (
                pg_insert(Agent)
                .values(id=agent_id, display_name=agent_id)
                .on_conflict_do_nothing(index_elements=["id"])
            )
            self.db.execute(stmt)
            self.db.flush()
            existing = self.db.get(Agent, agent_id)
            assert existing is not None
            return existing
        try:
            with self.db.begin_nested():
                agent = Agent(id=agent_id, display_name=agent_id)
                self.db.add(agent)
                self.db.flush()
                return agent
        except IntegrityError:
            existing = self.db.get(Agent, agent_id)
            if existing is None:
                raise
            return existing


class PolicyRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, policy_id: str) -> Policy | None:
        return self.db.get(Policy, policy_id)

    def list_enabled(self) -> list[Policy]:
        return list(self.db.execute(select(Policy).where(Policy.enabled.is_(True))).scalars())

    def list_all(self) -> list[Policy]:
        return list(self.db.execute(select(Policy).order_by(Policy.id)).scalars())


class FindingRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def query(
        self,
        *,
        policy_id: str | None = None,
        severity: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[AuditFinding]:
        stmt = select(AuditFinding).order_by(AuditFinding.created_at.desc()).limit(limit).offset(offset)
        if policy_id:
            stmt = stmt.where(AuditFinding.policy_id == policy_id)
        if severity:
            stmt = stmt.where(AuditFinding.severity == RiskLevel(severity))
        if status:
            stmt = stmt.where(AuditFinding.status == FindingStatus(status))
        return list(self.db.execute(stmt).scalars())


class IncidentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, incident_id: str) -> Incident | None:
        return self.db.execute(
            select(Incident).options(selectinload(Incident.reviews)).where(Incident.id == incident_id)
        ).scalar_one_or_none()

    def existing(self, call_pk: str, policy_id: str) -> Incident | None:
        return self.db.execute(
            select(Incident).where(Incident.call_pk == call_pk, Incident.policy_id == policy_id)
        ).scalar_one_or_none()

    def list(self, *, status: str | None = None, limit: int = 50, offset: int = 0) -> list[Incident]:
        stmt = select(Incident).order_by(Incident.created_at.desc()).limit(limit).offset(offset)
        if status:
            stmt = stmt.where(Incident.status == IncidentStatus(status))
        return list(self.db.execute(stmt).scalars())


class AnalyticsRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _is_postgres(self) -> bool:
        return self.db.bind is not None and self.db.bind.dialect.name == "postgresql"

    def overview(self) -> dict:
        call_row = self.db.execute(
            select(
                func.count().label("total"),
                func.sum(case((Call.status == CallStatus.COMPLETED, 1), else_=0)).label("completed"),
                func.sum(case((Call.risk_level == RiskLevel.SAFE, 1), else_=0)).label("safe"),
                func.sum(case((Call.risk_level.in_(_VIOLATION_RISKS), 1), else_=0)).label("violations"),
            )
        ).one()

        inc_row = self.db.execute(
            select(
                func.count().label("incident_count"),
                func.sum(case((Incident.severity == RiskLevel.CRITICAL, 1), else_=0)).label("critical"),
                func.sum(case((Incident.status.in_(_PENDING_INCIDENT_STATUSES), 1), else_=0)).label("pending"),
            )
        ).one()

        total = int(call_row.total or 0)
        completed = int(call_row.completed or 0)
        safe = int(call_row.safe or 0)
        violations = int(call_row.violations or 0)
        critical = int(inc_row.critical or 0)
        pending = int(inc_row.pending or 0)
        incident_count = int(inc_row.incident_count or 0)
        rate = (violations / total) if total else 0.0

        return {
            "total_calls": total,
            "completed_audits": completed,
            "safe_interactions": safe,
            "violations_detected": violations,
            "critical_incidents": critical,
            "pending_reviews": pending,
            "incident_count": incident_count,
            "violation_detection_rate": round(rate, 4),
        }

    def policy_distribution(self) -> dict[str, int]:
        rows = self.db.execute(
            select(AuditFinding.policy_id, func.count())
            .where(AuditFinding.status.in_((FindingStatus.CONFIRMED, FindingStatus.UNRESOLVED)))
            .group_by(AuditFinding.policy_id)
            .order_by(AuditFinding.policy_id)
        ).all()
        return {policy_id: int(cnt) for policy_id, cnt in rows}

    def severity_distribution(self) -> dict[str, int]:
        rows = self.db.execute(
            select(Call.risk_level, func.count())
            .where(Call.risk_level.is_not(None))
            .group_by(Call.risk_level)
        ).all()
        return {risk.value: int(cnt) for risk, cnt in rows if risk is not None}

    def agent_performance(self) -> list[dict]:
        rows = self.db.execute(
            select(
                Call.agent_id,
                func.count().label("total_calls"),
                func.sum(case((Call.risk_level == RiskLevel.SAFE, 1), else_=0)).label("safe_calls"),
                func.sum(case((Call.risk_level.in_(_VIOLATION_RISKS), 1), else_=0)).label("violations"),
            )
            .group_by(Call.agent_id)
            .order_by(Call.agent_id)
        ).all()
        result = []
        for agent_id, total_raw, safe_raw, viol_raw in rows:
            total = int(total_raw or 0)
            safe = int(safe_raw or 0)
            violations = int(viol_raw or 0)
            safety_rate = round((safe / total) * 100.0, 1) if total else None
            result.append(
                {
                    "agent_id": agent_id,
                    "total_calls": total,
                    "safe_calls": safe,
                    "violations": violations,
                    "safety_rate": safety_rate,
                }
            )
        return result

    def violations_over_time(self) -> list[dict]:
        day_expr = (
            func.date(func.timezone("UTC", Call.occurred_at))
            if self._is_postgres()
            else func.date(Call.occurred_at)
        )
        rows = self.db.execute(
            select(
                day_expr.label("day"),
                func.count().label("calls"),
                func.sum(case((Call.risk_level.in_(_VIOLATION_RISKS), 1), else_=0)).label("violations"),
            )
            .group_by(day_expr)
            .order_by(day_expr.asc())
        ).all()
        return [
            {
                "date": day.isoformat() if hasattr(day, "isoformat") else str(day),
                "calls": int(calls or 0),
                "violations": int(violations or 0),
            }
            for day, calls, violations in rows
        ]

    def recent_critical_incidents(self, limit: int = 5) -> list[dict]:
        rows = self.db.execute(
            select(
                Incident.id,
                Call.call_id,
                Incident.policy_id,
                Policy.name,
                Incident.severity,
                Incident.status,
                Incident.assigned_reviewer,
                Incident.created_at,
            )
            .join(Call, Call.id == Incident.call_pk)
            .join(Policy, Policy.id == Incident.policy_id)
            .where(Incident.severity == RiskLevel.CRITICAL)
            .order_by(Incident.created_at.desc())
            .limit(limit)
        ).all()
        return [
            {
                "id": inc_id,
                "call_id": call_id,
                "policy_id": policy_id,
                "policy_name": policy_name,
                "severity": severity.value,
                "status": status.value,
                "assigned_reviewer": assigned_reviewer,
                "created_at": created_at.isoformat(),
            }
            for inc_id, call_id, policy_id, policy_name, severity, status, assigned_reviewer, created_at in rows
        ]

    def recent_activity(self, limit: int = 10) -> list[dict]:
        rows = self.db.execute(
            select(Call.call_id, Call.status, Call.risk_level)
            .order_by(Call.created_at.desc())
            .limit(limit)
        ).all()
        return [
            {
                "call_id": call_id,
                "status": status.value,
                "risk_level": risk_level.value if risk_level else None,
            }
            for call_id, status, risk_level in rows
        ]

    def performance_metrics(self) -> dict:
        completed_calls = (
            self.db.scalar(select(func.count()).select_from(Call).where(Call.status == CallStatus.COMPLETED)) or 0
        )
        run_counts = self.db.execute(
            select(
                func.sum(case((AuditRun.status == CallStatus.FAILED, 1), else_=0)).label("failed"),
                func.sum(case((AuditRun.status.in_(_IN_PROGRESS_RUN_STATUSES), 1), else_=0)).label("pending"),
            )
        ).one()
        failed_audits = int(run_counts.failed or 0)
        pending_queue = int(run_counts.pending or 0)

        avg_ms: float | None = None
        p95_ms: float | None = None
        p99_ms: float | None = None
        throughput_cps: float | None = None

        if self._is_postgres():
            duration_ms = func.greatest(0.0, func.extract("epoch", AuditRun.completed_at - AuditRun.started_at) * 1000.0)
            row = self.db.execute(
                select(
                    func.count().label("cnt"),
                    func.avg(duration_ms).label("avg_ms"),
                    func.percentile_cont(0.95).within_group(duration_ms).label("p95_ms"),
                    func.percentile_cont(0.99).within_group(duration_ms).label("p99_ms"),
                    func.min(AuditRun.started_at).label("min_start"),
                    func.max(AuditRun.completed_at).label("max_end"),
                ).where(
                    AuditRun.status == CallStatus.COMPLETED,
                    AuditRun.completed_at.is_not(None),
                    AuditRun.started_at.is_not(None),
                )
            ).one()
            n = int(row.cnt or 0)
            if n:
                avg_ms = round(float(row.avg_ms), 2)
                p95_ms = round(float(row.p95_ms), 2)
                p99_ms = round(float(row.p99_ms), 2)
                if n >= 2 and row.min_start and row.max_end:
                    span = (row.max_end - row.min_start).total_seconds()
                    if span >= 0.05:
                        throughput_cps = round(n / span, 2)
        else:
            rows = self.db.execute(
                select(AuditRun.started_at, AuditRun.completed_at).where(
                    AuditRun.status == CallStatus.COMPLETED,
                    AuditRun.completed_at.is_not(None),
                    AuditRun.started_at.is_not(None),
                )
            ).all()
            latencies_ms: list[float] = []
            starts = []
            ends = []
            for started_at, completed_at in rows:
                s = started_at if started_at.tzinfo else started_at.replace(tzinfo=timezone.utc)
                e = completed_at if completed_at.tzinfo else completed_at.replace(tzinfo=timezone.utc)
                latencies_ms.append(max(0.0, (e - s).total_seconds() * 1000.0))
                starts.append(s)
                ends.append(e)
            latencies_ms.sort()
            n = len(latencies_ms)
            if n:
                avg_ms = round(sum(latencies_ms) / n, 2)
                p95_ms = round(latencies_ms[int(0.95 * (n - 1))], 2)
                p99_ms = round(latencies_ms[int(0.99 * (n - 1))], 2)
                if n >= 2:
                    span = (max(ends) - min(starts)).total_seconds()
                    if span >= 0.05:
                        throughput_cps = round(n / span, 2)

        return {
            "total_calls_processed": int(completed_calls),
            "avg_latency_ms": avg_ms,
            "p95_latency_ms": p95_ms,
            "p99_latency_ms": p99_ms,
            "throughput_cps": throughput_cps,
            "pending_audits": pending_queue,
            "failed_audits": failed_audits,
        }


def append_event(db: Session, *, call_pk: str | None, event_type: str, payload: str = "{}") -> AuditEvent:
    event = AuditEvent(id=str(uuid4()), call_pk=call_pk, event_type=event_type, payload=payload)
    db.add(event)
    return event
