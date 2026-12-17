"""Extraction columns on `coa.project` and table `coa_internal.extraction_attempt` (AD-38, AD-41).

Frozen: columns and literals are inline, not imported from `tables.py`. The new `coa`
columns break no reader, so the contract version moves to `0.2.0` (INV-9). CDB reads them
through the table-level grant on `coa.project`; this revision grants nothing.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "coa"
INTERNAL = "coa_internal"
MODEL_VERSION = "0.2.0"
PREVIOUS_MODEL_VERSION = "0.1.0"

DESCRIPTIONS = ("public_description", "internal_description", "generated_description")


def _set_model_version(version: str) -> None:
    op.execute(
        sa.text(
            f"UPDATE {SCHEMA}.coa_meta SET model_version = :version, migrated_at = now() "
            "WHERE id = 1"
        ).bindparams(version=version)
    )


def upgrade() -> None:
    for name in DESCRIPTIONS:
        op.add_column(
            "project",
            sa.Column(
                name, postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")
            ),
            schema=SCHEMA,
        )
    op.add_column(
        "project",
        sa.Column(
            "extraction_source_keys",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        schema=SCHEMA,
    )
    op.add_column("project", sa.Column("extraction_model", sa.Text), schema=SCHEMA)
    op.add_column("project", sa.Column("extraction_prompt_version", sa.CHAR(64)), schema=SCHEMA)
    op.add_column("project", sa.Column("extracted_at", sa.DateTime(timezone=True)), schema=SCHEMA)
    for name in DESCRIPTIONS:
        op.create_check_constraint(
            f"project_{name}_check", "project", f"jsonb_typeof({name}) = 'object'", schema=SCHEMA
        )
    op.create_check_constraint(
        "project_extraction_source_keys_check",
        "project",
        "jsonb_typeof(extraction_source_keys) = 'array'",
        schema=SCHEMA,
    )

    op.create_table(
        "extraction_attempt",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("source_system", sa.Text, nullable=False),
        sa.Column("project_key", sa.Text, nullable=False),
        sa.Column("work_key", sa.CHAR(64), nullable=False),
        sa.Column("config_version", sa.CHAR(64), nullable=False),
        sa.Column("file_version_keys", postgresql.JSONB, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("retried", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("reason", sa.Text),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "status IN ('written', 'rejected', 'no_text')",
            name="extraction_attempt_status_check",
        ),
        schema=INTERNAL,
    )
    op.create_index(
        "ix_extraction_attempt_project",
        "extraction_attempt",
        ["source_system", "project_key", "created_at"],
        schema=INTERNAL,
    )
    _set_model_version(MODEL_VERSION)


def downgrade() -> None:
    op.drop_table("extraction_attempt", schema=INTERNAL)
    for name in (
        *DESCRIPTIONS,
        "extraction_source_keys",
        "extraction_model",
        "extraction_prompt_version",
        "extracted_at",
    ):
        op.drop_column("project", name, schema=SCHEMA)
    _set_model_version(PREVIOUS_MODEL_VERSION)
