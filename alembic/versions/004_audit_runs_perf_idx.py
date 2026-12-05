"""add composite index on audit_runs for analytics latency queries

Revision ID: 004
Revises: 003
Create Date: 2026-12-06
"""

from typing import Sequence, Union

from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index("ix_audit_runs_perf", "audit_runs", ["status", "completed_at", "started_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_runs_perf", table_name="audit_runs")
