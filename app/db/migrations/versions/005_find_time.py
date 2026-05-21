"""find-a-time: availability_requests + availability_responses

Revision ID: 005_find_time
Revises: 004_attendance
Create Date: 2026-05-21
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "005_find_time"
down_revision: str | None = "004_attendance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "availability_requests",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "group_id",
            sa.String(),
            sa.ForeignKey("groups.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),  # Monday of the chosen week
        sa.Column("status", sa.String(), nullable=False, server_default="open"),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "idx_availability_requests_group", "availability_requests", ["group_id", "created_at"]
    )

    op.create_table(
        "availability_responses",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "request_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("availability_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=False),
        sa.Column("display_name", sa.String(), nullable=False),
        sa.Column("day_index", sa.SmallInteger(), nullable=False),  # 0=Mon ... 6=Sun
        sa.Column("slot_index", sa.SmallInteger(), nullable=False),  # 0=AM, 1=PM, 2=EVE
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "request_id", "telegram_user_id", "day_index", "slot_index",
            name="uq_availability_response",
        ),
    )


def downgrade() -> None:
    op.drop_table("availability_responses")
    op.drop_index("idx_availability_requests_group", table_name="availability_requests")
    op.drop_table("availability_requests")
