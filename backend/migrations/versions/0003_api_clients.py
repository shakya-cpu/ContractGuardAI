"""Add API clients and revocable client access tokens."""
from alembic import op
import sqlalchemy as sa

revision = "0003_api_clients"
down_revision = "0002_identity_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "api_clients",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_id", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("client_secret_hash", sa.String(length=512), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("client_id", name="uq_api_clients_client_id"),
    )
    op.create_index("ix_api_clients_created_by", "api_clients", ["created_by"])

    op.create_table(
        "api_client_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("api_client_id", sa.Integer(), sa.ForeignKey("api_clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_id", sa.String(length=36), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("token_id", name="uq_api_client_sessions_token_id"),
    )
    op.create_index("ix_api_client_sessions_api_client_id", "api_client_sessions", ["api_client_id"])


def downgrade() -> None:
    op.drop_index("ix_api_client_sessions_api_client_id", table_name="api_client_sessions")
    op.drop_table("api_client_sessions")
    op.drop_index("ix_api_clients_created_by", table_name="api_clients")
    op.drop_table("api_clients")
