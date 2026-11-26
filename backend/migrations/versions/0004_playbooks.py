"""Add playbooks and immutable uploaded versions."""
from alembic import op
import sqlalchemy as sa

revision = "0004_playbooks"
down_revision = "0003_api_clients"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "playbooks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.String(length=2000), server_default="", nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_playbooks_name", "playbooks", ["name"])
    op.create_index("ix_playbooks_created_by", "playbooks", ["created_by"])

    op.create_table(
        "playbook_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("playbook_id", sa.Integer(), sa.ForeignKey("playbooks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=16), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("extraction_status", sa.String(length=24), server_default="not_started", nullable=False),
        sa.Column("error_message", sa.String(length=2000), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'active', 'inactive', 'failed')", name="ck_playbook_versions_status"),
        sa.UniqueConstraint("playbook_id", "version_number", name="uq_playbook_version_number"),
        sa.UniqueConstraint("storage_key", name="uq_playbook_versions_storage_key"),
    )
    op.create_index("ix_playbook_versions_playbook_id", "playbook_versions", ["playbook_id"])
    op.create_index("ix_playbook_versions_created_by", "playbook_versions", ["created_by"])


def downgrade() -> None:
    op.drop_index("ix_playbook_versions_created_by", table_name="playbook_versions")
    op.drop_index("ix_playbook_versions_playbook_id", table_name="playbook_versions")
    op.drop_table("playbook_versions")
    op.drop_index("ix_playbooks_created_by", table_name="playbooks")
    op.drop_index("ix_playbooks_name", table_name="playbooks")
    op.drop_table("playbooks")
