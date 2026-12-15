"""Create the schemas coa and coa_internal.

Revision ID: 0001
Revises:
Create Date: 2026-12-15
"""

from collections.abc import Sequence

from alembic import op

from coa.target.tables import COA, COA_INTERNAL

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(f"CREATE SCHEMA IF NOT EXISTS {COA}")
    # env.py already created it for the version table; kept here so the history is complete.
    op.execute(f"CREATE SCHEMA IF NOT EXISTS {COA_INTERNAL}")


def downgrade() -> None:
    # coa_internal stays: it holds the version table Alembic is updating.
    op.execute(f"DROP SCHEMA {COA}")
