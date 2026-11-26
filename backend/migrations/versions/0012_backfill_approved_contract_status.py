"""Backfill completed status for previously approved contracts."""

from alembic import op

revision = "0012_backfill_approved"
down_revision = "0011_completed_contract_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE contracts SET status = 'completed' WHERE decision_status = 'approved' AND status = 'ready'")


def downgrade() -> None:
    op.execute("UPDATE contracts SET status = 'ready' WHERE decision_status = 'approved' AND status = 'completed'")
