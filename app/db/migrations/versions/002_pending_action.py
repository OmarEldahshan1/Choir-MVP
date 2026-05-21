"""pending_action: per-group slot for a half-finished intent

Revision ID: 002_pending_action
Revises: 001_init
Create Date: 2026-05-21
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "002_pending_action"
down_revision: str | None = "001_init"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column("pending_action", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("groups", "pending_action")
