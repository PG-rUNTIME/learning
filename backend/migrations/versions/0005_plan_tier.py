"""Plan tier (free / basic / pro).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-10
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}
    if "plan_tier" not in cols:
        with op.batch_alter_table("users") as batch:
            batch.add_column(sa.Column("plan_tier", sa.String(length=16), nullable=True))
    # Anyone who already bought a pass keeps full access until it ends
    op.execute("UPDATE users SET plan_tier = 'pro' WHERE plan_expires_at IS NOT NULL")


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("plan_tier")
