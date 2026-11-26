"""Persist final contract review outcomes."""

from alembic import op
import sqlalchemy as sa

revision = "0010_contract_decision"
down_revision = "0009_finding_reviewer_decisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("contracts", sa.Column("decision_status", sa.String(length=32), nullable=True))
    op.add_column("contracts", sa.Column("decision_note", sa.Text(), nullable=True))
    op.add_column("contracts", sa.Column("decided_by", sa.Integer(), nullable=True))
    op.add_column("contracts", sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "ck_contracts_decision_status",
        "contracts",
        "decision_status IS NULL OR decision_status IN ('approved', 'approved_with_changes', 'rejected', 'escalated')",
    )
    op.create_foreign_key("fk_contracts_decided_by_users", "contracts", "users", ["decided_by"], ["id"], ondelete="SET NULL")
    op.create_index("ix_contracts_decided_by", "contracts", ["decided_by"])


def downgrade() -> None:
    op.drop_index("ix_contracts_decided_by", table_name="contracts")
    op.drop_constraint("fk_contracts_decided_by_users", "contracts", type_="foreignkey")
    op.drop_constraint("ck_contracts_decision_status", "contracts", type_="check")
    op.drop_column("contracts", "decided_at")
    op.drop_column("contracts", "decided_by")
    op.drop_column("contracts", "decision_note")
    op.drop_column("contracts", "decision_status")
