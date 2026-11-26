"""Mark finally approved contracts as completed."""

from alembic import op

revision = "0011_completed_contract_status"
down_revision = "0010_contract_decision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_contracts_status", "contracts", type_="check")
    op.create_check_constraint(
        "ck_contracts_status",
        "contracts",
        "status IN ('uploaded', 'processing', 'ready', 'failed', 'completed')",
    )


def downgrade() -> None:
    op.execute("UPDATE contracts SET status = 'ready' WHERE status = 'completed'")
    op.drop_constraint("ck_contracts_status", "contracts", type_="check")
    op.create_check_constraint(
        "ck_contracts_status",
        "contracts",
        "status IN ('uploaded', 'processing', 'ready', 'failed')",
    )
