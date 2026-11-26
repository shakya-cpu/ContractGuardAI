"""Persist review findings and exact retrieved policy evidence."""

from alembic import op
import sqlalchemy as sa

revision = "0007_review_evaluation"
down_revision = "0006_contract_intake"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_reviews_status", "reviews", type_="check")
    op.create_check_constraint("ck_reviews_status", "reviews", "status IN ('queued', 'evaluating', 'ready', 'failed')")
    op.add_column("reviews", sa.Column("error_message", sa.String(length=2000), nullable=True))

    op.create_table(
        "findings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("review_id", sa.Integer(), sa.ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contract_clause_id", sa.Integer(), sa.ForeignKey("contract_clauses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=False),
        sa.Column("issue", sa.Text(), nullable=False),
        sa.Column("exposure", sa.Text(), nullable=False),
        sa.Column("policy_position", sa.Text(), nullable=False),
        sa.Column("recommended_action", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="open", nullable=False),
        sa.Column("evaluation_provider", sa.String(length=80), nullable=False),
        sa.CheckConstraint("risk_level IN ('UNASSESSED', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL')", name="ck_findings_risk_level"),
        sa.CheckConstraint("status IN ('open', 'accepted', 'edited', 'rejected', 'legal_review')", name="ck_findings_status"),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_findings_confidence"),
        sa.UniqueConstraint("review_id", "contract_clause_id", name="uq_finding_review_clause"),
    )
    op.create_index("ix_findings_review_id", "findings", ["review_id"])
    op.create_index("ix_findings_contract_clause_id", "findings", ["contract_clause_id"])

    op.create_table(
        "retrieved_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("finding_id", sa.Integer(), sa.ForeignKey("findings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_chunk_id", sa.Integer(), sa.ForeignKey("policy_chunks.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("similarity", sa.Float(), nullable=False),
        sa.Column("quoted_text", sa.Text(), nullable=False),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("source_section", sa.String(length=500), nullable=False),
        sa.CheckConstraint("rank > 0", name="ck_retrieved_evidence_rank"),
        sa.CheckConstraint("similarity >= -1 AND similarity <= 1", name="ck_retrieved_evidence_similarity"),
        sa.UniqueConstraint("finding_id", "rank", name="uq_retrieved_evidence_rank"),
    )
    op.create_index("ix_retrieved_evidence_finding_id", "retrieved_evidence", ["finding_id"])
    op.create_index("ix_retrieved_evidence_policy_chunk_id", "retrieved_evidence", ["policy_chunk_id"])


def downgrade() -> None:
    op.drop_index("ix_retrieved_evidence_policy_chunk_id", table_name="retrieved_evidence")
    op.drop_index("ix_retrieved_evidence_finding_id", table_name="retrieved_evidence")
    op.drop_table("retrieved_evidence")
    op.drop_index("ix_findings_contract_clause_id", table_name="findings")
    op.drop_index("ix_findings_review_id", table_name="findings")
    op.drop_table("findings")
    op.drop_column("reviews", "error_message")
    op.drop_constraint("ck_reviews_status", "reviews", type_="check")
    op.create_check_constraint("ck_reviews_status", "reviews", "status IN ('queued', 'ready', 'failed')")
