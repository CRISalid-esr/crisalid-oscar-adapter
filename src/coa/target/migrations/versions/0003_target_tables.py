"""Create the seven target tables and write the model version (AD-11 to AD-17).

Frozen: columns and vocabulary literals are inline, not imported from `tables.py` or
`vocab.py`, so a later code change cannot rewrite this revision. CDB reads the new tables
through the default privileges of 0002; this revision grants nothing.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import SchemaItem

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "coa"
MODEL_VERSION = "0.1.0"

TABLES = (
    "organisation",
    "person",
    "project",
    "funding",
    "participation",
    "organisation_role",
    "file_version",
)
"""Dependency order; the downgrade drops them in reverse."""


def _bookkeeping(table: str) -> list[SchemaItem]:
    return [
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("source_system", sa.Text, nullable=False),
        sa.Column("source_key", sa.Text, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fingerprint", sa.CHAR(64), nullable=False),
        sa.UniqueConstraint("source_system", "source_key", name=f"{table}_source_uq"),
    ]


def _ref(table: str, column: str, target: str, *, nullable: bool) -> list[SchemaItem]:
    return [
        sa.Column(column, sa.Text, nullable=nullable),
        sa.ForeignKeyConstraint(
            ["source_system", column],
            [f"{SCHEMA}.{target}.source_system", f"{SCHEMA}.{target}.source_key"],
            name=f"{table}_{column}_fk",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
    ]


def _identifiers() -> sa.Column[object]:
    return sa.Column(
        "identifiers", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")
    )


def _create_indexes(table: str, *ref_columns: str) -> None:
    op.create_index(
        f"ix_{table}_source_updated", table, ["source_system", "updated_at"], schema=SCHEMA
    )
    for column in ref_columns:
        op.create_index(f"ix_{table}_{column}", table, ["source_system", column], schema=SCHEMA)


def upgrade() -> None:
    op.create_table(
        "organisation",
        *_bookkeeping("organisation"),
        *_ref("organisation", "parent_key", "organisation", nullable=True),
        sa.Column("name", sa.Text),
        sa.Column("short_name", sa.Text),
        sa.Column("type_label", sa.Text),
        sa.Column("country_code", sa.CHAR(2)),
        sa.Column("city", sa.Text),
        sa.Column("url", sa.Text),
        _identifiers(),
        schema=SCHEMA,
    )
    _create_indexes("organisation", "parent_key")

    op.create_table(
        "person",
        *_bookkeeping("person"),
        sa.Column("given_name", sa.Text),
        sa.Column("family_name", sa.Text),
        _identifiers(),
        schema=SCHEMA,
    )
    _create_indexes("person")

    op.create_table(
        "project",
        *_bookkeeping("project"),
        *_ref("project", "parent_key", "project", nullable=True),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("code", sa.Text),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("acronym", sa.Text),
        sa.Column("description", sa.Text),
        sa.Column("status", sa.Text),
        sa.Column("source_status_label", sa.Text),
        sa.Column("start_date", sa.Date),
        sa.Column("end_date", sa.Date),
        sa.Column(
            "subjects", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.CheckConstraint(
            "kind IN ('project', 'work_package', 'task')",
            name="project_kind_check",
        ),
        sa.CheckConstraint(
            "status IN ('in_preparation', 'awaiting_start', 'ongoing', 'completed', 'aborted')",
            name="project_status_check",
        ),
        schema=SCHEMA,
    )
    _create_indexes("project", "parent_key")

    op.create_table(
        "funding",
        *_bookkeeping("funding"),
        *_ref("funding", "project_key", "project", nullable=False),
        sa.Column("name", sa.Text),
        sa.Column("status", sa.Text),
        sa.Column("source_status_label", sa.Text),
        sa.Column("start_date", sa.Date),
        sa.Column("end_date", sa.Date),
        sa.Column("amount", sa.Numeric(18, 2)),
        sa.Column("currency", sa.CHAR(3)),
        _identifiers(),
        sa.CheckConstraint(
            "status IN ('planned', 'requested', 'granted', 'not_granted', 'ongoing', "
            "'completed', 'terminated')",
            name="funding_status_check",
        ),
        sa.CheckConstraint(
            "amount IS NULL OR currency IS NOT NULL",
            name="funding_currency_check",
        ),
        schema=SCHEMA,
    )
    _create_indexes("funding", "project_key")

    op.create_table(
        "participation",
        *_bookkeeping("participation"),
        *_ref("participation", "project_key", "project", nullable=False),
        *_ref("participation", "funding_key", "funding", nullable=True),
        *_ref("participation", "person_key", "person", nullable=False),
        sa.Column("role", sa.Text, nullable=False),
        sa.Column("source_role_label", sa.Text),
        sa.Column("start_date", sa.Date),
        sa.Column("end_date", sa.Date),
        sa.Column("planned_hours", sa.Numeric(10, 2)),
        sa.CheckConstraint(
            "role IN ('principal_investigator', 'project_member', 'project_manager')",
            name="participation_role_check",
        ),
        schema=SCHEMA,
    )
    _create_indexes("participation", "project_key", "funding_key", "person_key")

    op.create_table(
        "organisation_role",
        *_bookkeeping("organisation_role"),
        *_ref("organisation_role", "project_key", "project", nullable=False),
        *_ref("organisation_role", "funding_key", "funding", nullable=True),
        *_ref("organisation_role", "organisation_key", "organisation", nullable=False),
        sa.Column("role", sa.Text, nullable=False),
        sa.Column("source_role_label", sa.Text),
        sa.Column("start_date", sa.Date),
        sa.Column("end_date", sa.Date),
        sa.CheckConstraint(
            "role IN ('funder', 'co_funder', 'coordinator', 'beneficiary', "
            "'associated_partner', 'affiliated_entity', 'subcontractor', "
            "'host_institution', 'managing_institution')",
            name="organisation_role_role_check",
        ),
        schema=SCHEMA,
    )
    _create_indexes("organisation_role", "project_key", "funding_key", "organisation_key")

    op.create_table(
        "file_version",
        *_bookkeeping("file_version"),
        *_ref("file_version", "funding_key", "funding", nullable=False),
        sa.Column("file_name", sa.Text),
        sa.Column("mime_type", sa.Text),
        sa.Column("size_bytes", sa.BigInteger),
        sa.Column("version", sa.Integer),
        sa.Column("uploaded_at", sa.DateTime(timezone=True)),
        sa.Column("confidential", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("source_document_type_id", sa.Text),
        sa.Column("source_document_type_label", sa.Text),
        sa.Column("source_path", sa.Text, nullable=False),
        schema=SCHEMA,
    )
    _create_indexes("file_version", "funding_key")

    op.execute(
        sa.text(
            f"INSERT INTO {SCHEMA}.coa_meta (id, model_version, migrated_at) "
            "VALUES (1, :version, now()) "
            "ON CONFLICT (id) DO UPDATE "
            "SET model_version = EXCLUDED.model_version, migrated_at = EXCLUDED.migrated_at"
        ).bindparams(version=MODEL_VERSION)
    )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table, schema=SCHEMA)
    op.execute(f"DELETE FROM {SCHEMA}.coa_meta")
