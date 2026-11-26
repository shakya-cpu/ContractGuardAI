"""Persist extracted playbook rules, chunks, and vector embeddings."""

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision = "0005_policy_extraction"
down_revision = "0004_playbooks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("playbook_versions", sa.Column("extracted_page_count", sa.Integer(), server_default="0", nullable=False))
    op.add_column("playbook_versions", sa.Column("embedding_provider", sa.String(length=80), nullable=True))

    op.create_table(
        "policy_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("playbook_version_id", sa.Integer(), sa.ForeignKey("playbook_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section", sa.String(length=500), server_default="Document", nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("rule_text", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("source_page", sa.Integer(), nullable=True),
    )
    op.create_index("ix_policy_rules_playbook_version_id", "policy_rules", ["playbook_version_id"])

    op.create_table(
        "policy_chunks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("playbook_version_id", sa.Integer(), sa.ForeignKey("playbook_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_rule_id", sa.Integer(), sa.ForeignKey("policy_rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("source_section", sa.String(length=500), server_default="Document", nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
    )
    op.create_index("ix_policy_chunks_playbook_version_id", "policy_chunks", ["playbook_version_id"])
    op.create_index("ix_policy_chunks_policy_rule_id", "policy_chunks", ["policy_rule_id"])
    op.create_index(
        "ix_policy_chunks_embedding_hnsw",
        "policy_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_policy_chunks_embedding_hnsw", table_name="policy_chunks")
    op.drop_index("ix_policy_chunks_policy_rule_id", table_name="policy_chunks")
    op.drop_index("ix_policy_chunks_playbook_version_id", table_name="policy_chunks")
    op.drop_table("policy_chunks")
    op.drop_index("ix_policy_rules_playbook_version_id", table_name="policy_rules")
    op.drop_table("policy_rules")
    op.drop_column("playbook_versions", "embedding_provider")
    op.drop_column("playbook_versions", "extracted_page_count")
