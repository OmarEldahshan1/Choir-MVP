"""member roster: role + is_active + last_seen_at + username

Revision ID: 003_member_roster
Revises: 002_pending_action
Create Date: 2026-05-21
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "003_member_roster"
down_revision: str | None = "002_pending_action"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("members", sa.Column("username", sa.String(), nullable=True))
    op.add_column("members", sa.Column("role", sa.String(), nullable=True))
    op.add_column(
        "members",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column("members", sa.Column("last_seen_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.create_index("idx_members_group_active", "members", ["group_id", "is_active"])


def downgrade() -> None:
    op.drop_index("idx_members_group_active", table_name="members")
    op.drop_column("members", "last_seen_at")
    op.drop_column("members", "is_active")
    op.drop_column("members", "role")
    op.drop_column("members", "username")
