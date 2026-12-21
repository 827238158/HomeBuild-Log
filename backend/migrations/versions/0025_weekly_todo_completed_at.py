"""记录周待办实际完成时间。"""

import sqlalchemy as sa
from alembic import op

revision = "0025_weekly_todo_completed_at"
down_revision = "0024_add_weekly_todos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("weekly_todos", sa.Column("completed_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("weekly_todos") as batch_op:
        batch_op.drop_column("completed_at")
