"""Email + password accounts.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("password_hash", sa.String(length=255), nullable=True))
    with op.batch_alter_table("refresh_tokens") as batch:
        batch.add_column(sa.Column("revoked_reason", sa.String(length=16), nullable=True))
    # Accounts that already signed in with Google have a verified email
    op.execute("UPDATE users SET email_verified = true WHERE google_sub IS NOT NULL")


def downgrade() -> None:
    with op.batch_alter_table("refresh_tokens") as batch:
        batch.drop_column("revoked_reason")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("password_hash")
        batch.drop_column("email_verified")
