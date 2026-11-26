"""Add private contracts, extracted clauses, and playbook-pinned reviews."""

from alembic import op
import sqlalchemy as sa

revision = "0006_contract_intake"
down_revision = "0005_policy_extraction"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "contracts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=16), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="uploaded", nullable=False),
        sa.Column("error_message", sa.String(length=2000), nullable=True),
        sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('uploaded', 'processing', 'ready', 'failed')", name="ck_contracts_status"),
        sa.UniqueConstraint("storage_key", name="uq_contracts_storage_key"),
    )
    op.create_index("ix_contracts_uploaded_by", "contracts", ["uploaded_by"])

    op.create_table(
        "contract_clauses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("contract_id", sa.Integer(), sa.ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("clause_type", sa.String(length=40), server_default="OTHER", nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("classification_confidence", sa.Float(), server_default="0", nullable=False),
        sa.UniqueConstraint("contract_id", "sequence", name="uq_contract_clause_sequence"),
    )
    op.create_index("ix_contract_clauses_contract_id", "contract_clauses", ["contract_id"])

    op.create_table(
        "reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("contract_id", sa.Integer(), sa.ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("playbook_version_id", sa.Integer(), sa.ForeignKey("playbook_versions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="queued", nullable=False),
        sa.Column("started_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('queued', 'ready', 'failed')", name="ck_reviews_status"),
    )
    op.create_index("ix_reviews_contract_id", "reviews", ["contract_id"])
    op.create_index("ix_reviews_playbook_version_id", "reviews", ["playbook_version_id"])
    op.create_index("ix_reviews_started_by", "reviews", ["started_by"])


def downgrade() -> None:
    op.drop_index("ix_reviews_started_by", table_name="reviews")
    op.drop_index("ix_reviews_playbook_version_id", table_name="reviews")
    op.drop_index("ix_reviews_contract_id", table_name="reviews")
    op.drop_table("reviews")
    op.drop_index("ix_contract_clauses_contract_id", table_name="contract_clauses")
    op.drop_table("contract_clauses")
    op.drop_index("ix_contracts_uploaded_by", table_name="contracts")
    op.drop_table("contracts")
