"""Create coa_meta and grant the CDB role read access to schema coa (AD-18).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy import text

from coa.target.settings import TargetSettings
from coa.target.tables import COA

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _quoted_cdb_role() -> str:
    """Return the CDB role, quoted for SQL, after checking that it exists."""
    settings = context.config.attributes["settings"]
    if not isinstance(settings, TargetSettings):
        raise TypeError("config.attributes['settings'] must be a TargetSettings")
    role = settings.cdb_role
    bind = op.get_bind()
    if not bind.execute(text("select 1 from pg_roles where rolname = :r"), {"r": role}).scalar():
        raise RuntimeError(f"CDB role {role!r} does not exist; create it before migrating")
    return bind.dialect.identifier_preparer.quote(role)


def upgrade() -> None:
    role = _quoted_cdb_role()
    op.create_table(
        "coa_meta",
        sa.Column("id", sa.SmallInteger, primary_key=True, autoincrement=False),
        sa.Column("model_version", sa.Text, nullable=False),
        sa.Column("migrated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1", name="coa_meta_single_row"),
        schema=COA,
    )
    op.execute(f"GRANT USAGE ON SCHEMA {COA} TO {role}")
    op.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {COA} TO {role}")
    op.execute(
        f"ALTER DEFAULT PRIVILEGES FOR ROLE current_user IN SCHEMA {COA} "
        f"GRANT SELECT ON TABLES TO {role}"
    )


def downgrade() -> None:
    role = _quoted_cdb_role()
    op.execute(
        f"ALTER DEFAULT PRIVILEGES FOR ROLE current_user IN SCHEMA {COA} "
        f"REVOKE SELECT ON TABLES FROM {role}"
    )
    op.execute(f"REVOKE SELECT ON ALL TABLES IN SCHEMA {COA} FROM {role}")
    op.execute(f"REVOKE USAGE ON SCHEMA {COA} FROM {role}")
    op.drop_table("coa_meta", schema=COA)
