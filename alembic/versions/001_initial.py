"""initial schema

Revision ID: 001
Revises:
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agents",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "policies",
        sa.Column("id", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "default_severity",
            sa.Enum("SAFE", "LOW", "MEDIUM", "HIGH", "CRITICAL", name="risklevel"),
            nullable=False,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False),
        sa.Column("mandatory", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "policy_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("policy_id", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("detection_conditions", sa.Text(), nullable=False),
        sa.Column("evidence_requirements", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["policy_id"], ["policies.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("policy_id", "version", name="uq_policy_version"),
    )

    op.create_table(
        "calls",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("call_id", sa.String(length=128), nullable=False),
        sa.Column("agent_id", sa.String(length=64), nullable=False),
        sa.Column("customer_id", sa.String(length=128), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum("RECEIVED", "PREPROCESSING", "DETECTING", "VERIFYING", "COMPLETED", "FAILED", name="callstatus"),
            nullable=False,
        ),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column(
            "risk_level",
            sa.Enum("SAFE", "LOW", "MEDIUM", "HIGH", "CRITICAL", name="risklevel"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("call_id", name="uq_calls_call_id"),
    )
    op.create_index("ix_calls_agent_status", "calls", ["agent_id", "status"], unique=False)
    op.create_index("ix_calls_timestamp", "calls", ["occurred_at"], unique=False)

    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("call_pk", sa.String(length=36), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.Enum("CUSTOMER", "AGENT", "SYSTEM", name="speakerrole"), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("normalized_text", sa.Text(), nullable=False),
        sa.Column("redacted_text", sa.Text(), nullable=False),
        sa.Column("contains_pii", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["call_pk"], ["calls.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_messages_call_seq", "conversation_messages", ["call_pk", "sequence"], unique=False)

    op.create_table(
        "audit_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("call_pk", sa.String(length=36), nullable=False),
        sa.Column(
            "status",
            sa.Enum("RECEIVED", "PREPROCESSING", "DETECTING", "VERIFYING", "COMPLETED", "FAILED", name="callstatus"),
            nullable=False,
        ),
        sa.Column(
            "outcome",
            sa.Enum("SAFE", "VIOLATION", "UNRESOLVED", "FAILED", name="auditoutcome"),
            nullable=True,
        ),
        sa.Column(
            "risk_level",
            sa.Enum("SAFE", "LOW", "MEDIUM", "HIGH", "CRITICAL", name="risklevel"),
            nullable=True,
        ),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("invariant_report", sa.Text(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["call_pk"], ["calls.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_runs_call", "audit_runs", ["call_pk"], unique=False)

    op.create_table(
        "audit_findings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("audit_run_id", sa.String(length=36), nullable=False),
        sa.Column("call_pk", sa.String(length=36), nullable=False),
        sa.Column("policy_id", sa.String(length=16), nullable=False),
        sa.Column(
            "source",
            sa.Enum("RULE", "AI", "RESOLVER", "INVARIANT", name="detectorsource"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("CANDIDATE", "CONFIRMED", "REJECTED", "UNRESOLVED", name="findingstatus"),
            nullable=False,
        ),
        sa.Column(
            "severity",
            sa.Enum("SAFE", "LOW", "MEDIUM", "HIGH", "CRITICAL", name="risklevel"),
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("message_sequence", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["audit_run_id"], ["audit_runs.id"]),
        sa.ForeignKeyConstraint(["call_pk"], ["calls.id"]),
        sa.ForeignKeyConstraint(["policy_id"], ["policies.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_findings_policy", "audit_findings", ["policy_id", "status"], unique=False)

    op.create_table(
        "incidents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("call_pk", sa.String(length=36), nullable=False),
        sa.Column("policy_id", sa.String(length=16), nullable=False),
        sa.Column(
            "severity",
            sa.Enum("SAFE", "LOW", "MEDIUM", "HIGH", "CRITICAL", name="risklevel"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("OPEN", "UNDER_REVIEW", "ESCALATED", "RESOLVED", "FALSE_POSITIVE", name="incidentstatus"),
            nullable=False,
        ),
        sa.Column("assigned_reviewer", sa.String(length=128), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["call_pk"], ["calls.id"]),
        sa.ForeignKeyConstraint(["policy_id"], ["policies.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("call_pk", "policy_id", name="uq_incident_call_policy"),
    )
    op.create_index("ix_incidents_status", "incidents", ["status", "severity"], unique=False)

    op.create_table(
        "review_decisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("incident_id", sa.String(length=36), nullable=False),
        sa.Column("reviewer", sa.String(length=128), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=False),
        sa.Column("to_status", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("call_pk", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["call_pk"], ["calls.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_events_call_time", "audit_events", ["call_pk", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_events_call_time", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_table("review_decisions")
    op.drop_index("ix_incidents_status", table_name="incidents")
    op.drop_table("incidents")
    op.drop_index("ix_findings_policy", table_name="audit_findings")
    op.drop_table("audit_findings")
    op.drop_index("ix_audit_runs_call", table_name="audit_runs")
    op.drop_table("audit_runs")
    op.drop_index("ix_messages_call_seq", table_name="conversation_messages")
    op.drop_table("conversation_messages")
    op.drop_index("ix_calls_timestamp", table_name="calls")
    op.drop_index("ix_calls_agent_status", table_name="calls")
    op.drop_table("calls")
    op.drop_table("policy_versions")
    op.drop_table("policies")
    op.drop_table("agents")
