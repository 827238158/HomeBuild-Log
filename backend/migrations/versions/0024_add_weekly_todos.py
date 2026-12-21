"""独立周待办。"""

import sqlalchemy as sa
from alembic import op

revision = "0024_add_weekly_todos"
down_revision = "0023_add_ledger_refund_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "weekly_todos",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("text", sa.String(500), nullable=False),
        sa.Column("done", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_weekly_todos_date", "weekly_todos", ["date"])


def downgrade() -> None:
    op.drop_table("weekly_todos")
