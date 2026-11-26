"""Persist human finding decisions, notes, and recommendation edits."""

from alembic import op
import sqlalchemy as sa

revision = "0009_finding_reviewer_decisions"
down_revision = "0008_evaluation_versioning"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("findings", sa.Column("reviewer_note", sa.Text(), nullable=True))
    op.add_column("findings", sa.Column("edited_recommendation", sa.Text(), nullable=True))
    op.add_column("findings", sa.Column("reviewed_by", sa.Integer(), nullable=True))
    op.add_column("findings", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        "fk_findings_reviewed_by_users",
        "findings",
        "users",
        ["reviewed_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_findings_reviewed_by", "findings", ["reviewed_by"])


def downgrade() -> None:
    op.drop_index("ix_findings_reviewed_by", table_name="findings")
    op.drop_constraint("fk_findings_reviewed_by_users", "findings", type_="foreignkey")
    op.drop_column("findings", "reviewed_at")
    op.drop_column("findings", "reviewed_by")
    op.drop_column("findings", "edited_recommendation")
    op.drop_column("findings", "reviewer_note")
