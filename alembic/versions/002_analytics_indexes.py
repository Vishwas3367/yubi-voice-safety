"""analytics and pagination indexes

Revision ID: 002
Revises: 001
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index("ix_calls_created_at", "calls", ["created_at"], unique=False)
    op.create_index("ix_calls_risk_level", "calls", ["risk_level"], unique=False)
    op.create_index("ix_audit_runs_status", "audit_runs", ["status"], unique=False)
    op.create_index("ix_findings_status_policy", "audit_findings", ["status", "policy_id"], unique=False)
    op.create_index("ix_findings_created_at", "audit_findings", ["created_at"], unique=False)
    op.create_index("ix_incidents_created_at", "incidents", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_incidents_created_at", table_name="incidents")
    op.drop_index("ix_findings_created_at", table_name="audit_findings")
    op.drop_index("ix_findings_status_policy", table_name="audit_findings")
    op.drop_index("ix_audit_runs_status", table_name="audit_runs")
    op.drop_index("ix_calls_risk_level", table_name="calls")
    op.drop_index("ix_calls_created_at", table_name="calls")
