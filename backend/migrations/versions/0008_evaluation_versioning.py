"""Record prompt and finding schema versions for reproducible evaluations."""

from alembic import op
import sqlalchemy as sa

revision = "0008_evaluation_versioning"
down_revision = "0007_review_evaluation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("findings", sa.Column("prompt_version", sa.String(length=80), server_default="contract-review-v1", nullable=False))
    op.add_column("findings", sa.Column("schema_version", sa.String(length=80), server_default="finding-v1", nullable=False))


def downgrade() -> None:
    op.drop_column("findings", "schema_version")
    op.drop_column("findings", "prompt_version")
