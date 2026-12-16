"""SQLAlchemy Core tables of the target model, on one `MetaData`.

Migration `0003` creates the same tables from inline definitions; the autogenerate and
`CHECK`-literal tests keep the two in step. Table `run` lives in `coa_internal`, outside the
contract; migration `0004` creates it. Migration `0005` adds the extraction columns of
`project` and table `extraction_attempt` (`coa_internal`).
"""

from enum import StrEnum

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.schema import SchemaItem

from coa.target.vocab import (
    FundingStatus,
    OrganisationRoleType,
    ParticipationRole,
    ProjectKind,
    ProjectStatus,
)

COA = "coa"
"""Schema of the published target model, the only schema CDB reads."""

COA_INTERNAL = "coa_internal"
"""Schema of COA's internal tables, outside the contract."""

metadata = MetaData()

coa_meta = Table(
    "coa_meta",
    metadata,
    Column("id", SmallInteger, primary_key=True, autoincrement=False),
    Column("model_version", Text, nullable=False),
    Column("migrated_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("id = 1", name="coa_meta_single_row"),
    schema=COA,
)


def _bookkeeping(table: str) -> list[SchemaItem]:
    """Columns, unique identity and change index every target table carries (AD-4, AD-9)."""
    return [
        Column("id", BigInteger, Identity(always=True), primary_key=True),
        Column("source_system", Text, nullable=False),
        Column("source_key", Text, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        Column("deleted_at", DateTime(timezone=True), nullable=True),
        Column("fingerprint", CHAR(64), nullable=False),
        UniqueConstraint("source_system", "source_key", name=f"{table}_source_uq"),
        Index(f"ix_{table}_source_updated", "source_system", "updated_at"),
    ]


def _ref(table: str, column: str, target: str, *, nullable: bool) -> list[SchemaItem]:
    """A `<x>_key` reference: column, composite deferrable foreign key and index (AD-12)."""
    return [
        Column(column, Text, nullable=nullable),
        ForeignKeyConstraint(
            ["source_system", column],
            [f"{COA}.{target}.source_system", f"{COA}.{target}.source_key"],
            name=f"{table}_{column}_fk",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index(f"ix_{table}_{column}", "source_system", column),
    ]


def _vocab_check(table: str, column: str, vocabulary: type[StrEnum]) -> CheckConstraint:
    """A `CHECK` listing exactly the values of `vocabulary` (AD-15)."""
    literals = ", ".join(f"'{value}'" for value in vocabulary)
    return CheckConstraint(f"{column} IN ({literals})", name=f"{table}_{column}_check")


def _identifiers() -> Column[object]:
    return Column("identifiers", JSONB, nullable=False, server_default=text("'[]'::jsonb"))


organisation = Table(
    "organisation",
    metadata,
    *_bookkeeping("organisation"),
    *_ref("organisation", "parent_key", "organisation", nullable=True),
    Column("name", Text),
    Column("short_name", Text),
    Column("type_label", Text),
    Column("country_code", CHAR(2)),
    Column("city", Text),
    Column("url", Text),
    _identifiers(),
    schema=COA,
)

person = Table(
    "person",
    metadata,
    *_bookkeeping("person"),
    Column("given_name", Text),
    Column("family_name", Text),
    _identifiers(),
    schema=COA,
)

DESCRIPTION_COLUMNS: tuple[str, ...] = (
    "public_description",
    "internal_description",
    "generated_description",
)
"""The three language-map columns of `project` (AD-38): language code to text."""

EXTRACTION_COLUMNS: tuple[str, ...] = (
    *DESCRIPTION_COLUMNS,
    "extraction_source_keys",
    "extraction_model",
    "extraction_prompt_version",
    "extracted_at",
)
"""The seven extraction columns of `project`; no target record carries them (AD-16)."""

project = Table(
    "project",
    metadata,
    *_bookkeeping("project"),
    *_ref("project", "parent_key", "project", nullable=True),
    Column("kind", Text, nullable=False),
    Column("code", Text),
    Column("name", Text, nullable=False),
    Column("acronym", Text),
    Column("description", Text),
    Column("status", Text),
    Column("source_status_label", Text),
    Column("start_date", Date),
    Column("end_date", Date),
    Column("subjects", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    # Extraction columns (AD-38): written by `coa extract generate` only, never by refresh.
    *[
        Column(name, JSONB, nullable=False, server_default=text("'{}'::jsonb"))
        for name in DESCRIPTION_COLUMNS
    ],
    Column("extraction_source_keys", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("extraction_model", Text),
    Column("extraction_prompt_version", CHAR(64)),
    Column("extracted_at", DateTime(timezone=True)),
    _vocab_check("project", "kind", ProjectKind),
    _vocab_check("project", "status", ProjectStatus),
    *[
        CheckConstraint(f"jsonb_typeof({name}) = 'object'", name=f"project_{name}_check")
        for name in DESCRIPTION_COLUMNS
    ],
    CheckConstraint(
        "jsonb_typeof(extraction_source_keys) = 'array'",
        name="project_extraction_source_keys_check",
    ),
    schema=COA,
)

funding = Table(
    "funding",
    metadata,
    *_bookkeeping("funding"),
    *_ref("funding", "project_key", "project", nullable=False),
    Column("name", Text),
    Column("status", Text),
    Column("source_status_label", Text),
    Column("start_date", Date),
    Column("end_date", Date),
    Column("amount", Numeric(18, 2)),
    Column("currency", CHAR(3)),
    _identifiers(),
    _vocab_check("funding", "status", FundingStatus),
    CheckConstraint("amount IS NULL OR currency IS NOT NULL", name="funding_currency_check"),
    schema=COA,
)

participation = Table(
    "participation",
    metadata,
    *_bookkeeping("participation"),
    *_ref("participation", "project_key", "project", nullable=False),
    *_ref("participation", "funding_key", "funding", nullable=True),
    *_ref("participation", "person_key", "person", nullable=False),
    Column("role", Text, nullable=False),
    Column("source_role_label", Text),
    Column("start_date", Date),
    Column("end_date", Date),
    Column("planned_hours", Numeric(10, 2)),
    _vocab_check("participation", "role", ParticipationRole),
    schema=COA,
)

organisation_role = Table(
    "organisation_role",
    metadata,
    *_bookkeeping("organisation_role"),
    *_ref("organisation_role", "project_key", "project", nullable=False),
    *_ref("organisation_role", "funding_key", "funding", nullable=True),
    *_ref("organisation_role", "organisation_key", "organisation", nullable=False),
    Column("role", Text, nullable=False),
    Column("source_role_label", Text),
    Column("start_date", Date),
    Column("end_date", Date),
    _vocab_check("organisation_role", "role", OrganisationRoleType),
    schema=COA,
)

file_version = Table(
    "file_version",
    metadata,
    *_bookkeeping("file_version"),
    *_ref("file_version", "funding_key", "funding", nullable=False),
    Column("file_name", Text),
    Column("mime_type", Text),
    Column("size_bytes", BigInteger),
    Column("version", Integer),
    Column("uploaded_at", DateTime(timezone=True)),
    Column("confidential", Boolean, nullable=False, server_default=false()),
    Column("source_document_type_id", Text),
    Column("source_document_type_label", Text),
    Column("source_path", Text, nullable=False),
    schema=COA,
)

TARGET_TABLES: tuple[Table, ...] = (
    organisation,
    person,
    project,
    funding,
    participation,
    organisation_role,
    file_version,
)
"""The seven target tables, in dependency order."""

RUN_STATUSES: tuple[str, ...] = ("running", "succeeded", "failed", "skipped", "abandoned")
"""Values of `run.status` (AD-24)."""

run = Table(
    "run",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("command", Text, nullable=False),
    Column("institution", Text),
    Column("source_system", Text),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("ended_at", DateTime(timezone=True)),
    Column("status", Text, nullable=False),
    Column("created", Integer),
    Column("updated", Integer),
    Column("deleted", Integer),
    Column("restored", Integer),
    Column("counts", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("error", Text),
    CheckConstraint(
        "status IN (" + ", ".join(f"'{status}'" for status in RUN_STATUSES) + ")",
        name="run_status_check",
    ),
    Index("ix_run_command_started", "command", "started_at"),
    schema=COA_INTERNAL,
)
"""One row per COA command run (AD-24); `id` is the `run_id` of the logs. Not in the contract:
CDB has no access to `coa_internal` (AD-18)."""

ATTEMPT_STATUSES: tuple[str, ...] = ("written", "rejected", "no_text")
"""Values of `extraction_attempt.status` (AD-41)."""

extraction_attempt = Table(
    "extraction_attempt",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("source_system", Text, nullable=False),
    Column("project_key", Text, nullable=False),
    Column("work_key", CHAR(64), nullable=False),
    Column("config_version", CHAR(64), nullable=False),
    Column("file_version_keys", JSONB, nullable=False),
    Column("status", Text, nullable=False),
    Column("retried", Boolean, nullable=False, server_default=false()),
    Column("reason", Text),
    Column("run_id", UUID(as_uuid=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(
        "status IN (" + ", ".join(f"'{status}'" for status in ATTEMPT_STATUSES) + ")",
        name="extraction_attempt_status_check",
    ),
    Index("ix_extraction_attempt_project", "source_system", "project_key", "created_at"),
    schema=COA_INTERNAL,
)
"""Work state of `coa extract generate`: one row per processed project and run (AD-41). No
foreign key, so a project's history survives any schema change; no unique key, so a project
may come back to an earlier work key (AD-40)."""
