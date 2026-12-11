"""Google sign-in: users can have an email/Google account instead of a phone number.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.alter_column("phone", existing_type=sa.String(length=20), nullable=True)
        batch.add_column(sa.Column("email", sa.String(length=254), nullable=True))
        batch.add_column(sa.Column("google_sub", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("avatar_url", sa.String(length=512), nullable=True))
        batch.create_index("ix_users_email", ["email"], unique=True)
        batch.create_index("ix_users_google_sub", ["google_sub"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_index("ix_users_google_sub")
        batch.drop_index("ix_users_email")
        batch.drop_column("avatar_url")
        batch.drop_column("google_sub")
        batch.drop_column("email")
        batch.alter_column("phone", existing_type=sa.String(length=20), nullable=False)
