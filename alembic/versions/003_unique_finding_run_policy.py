"""unique finding per audit run and policy

Revision ID: 003
Revises: 002
Create Date: 2026-12-06
"""

from typing import Sequence, Union

from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("audit_findings") as batch_op:
        batch_op.create_unique_constraint("uq_finding_run_policy", ["audit_run_id", "policy_id"])


def downgrade() -> None:
    with op.batch_alter_table("audit_findings") as batch_op:
        batch_op.drop_constraint("uq_finding_run_policy", type_="unique")
