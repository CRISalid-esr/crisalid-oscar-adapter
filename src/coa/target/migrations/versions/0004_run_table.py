"""Create the internal run table `coa_internal.run` (AD-24).

Frozen: columns and status literals are inline, not imported from `tables.py`. Schema `coa`
is unchanged, so `coa_meta.model_version` stays as it is (AD-17), and nothing is granted:
CDB has no access to `coa_internal` (AD-18).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "coa_internal"


def upgrade() -> None:
    op.create_table(
        "run",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("command", sa.Text, nullable=False),
        sa.Column("institution", sa.Text),
        sa.Column("source_system", sa.Text),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("created", sa.Integer),
        sa.Column("updated", sa.Integer),
        sa.Column("deleted", sa.Integer),
        sa.Column("restored", sa.Integer),
        sa.Column(
            "counts", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column("error", sa.Text),
        sa.CheckConstraint(
            "status IN ('running', 'succeeded', 'failed', 'skipped', 'abandoned')",
            name="run_status_check",
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_run_command_started", "run", ["command", "started_at"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_table("run", schema=SCHEMA)
