"""Structure role names and the `requester` participation role (E05 AD-51, AD-52).

Frozen: role lists are inline, not imported from `vocab.py`. The organisation roles
`host_institution` and `managing_institution` become `host_structure` and
`managing_structure`; existing rows, soft-deleted ones included, are renamed in place with a
new `updated_at` and their old fingerprint, which the next refresh rewrites. The
participation role `requester` is added. Below 1.0.0 this breaking change moves the contract
version to `0.3.0` (AD-52, INV-9).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "coa"
MODEL_VERSION = "0.3.0"
PREVIOUS_MODEL_VERSION = "0.2.0"

ORGANISATION_ROLE_CHECK = "organisation_role_role_check"
PARTICIPATION_ROLE_CHECK = "participation_role_check"

COMMON_ORGANISATION_ROLES = (
    "funder",
    "co_funder",
    "coordinator",
    "beneficiary",
    "associated_partner",
    "affiliated_entity",
    "subcontractor",
)
ORGANISATION_ROLES = (*COMMON_ORGANISATION_ROLES, "host_structure", "managing_structure")
PREVIOUS_ORGANISATION_ROLES = (
    *COMMON_ORGANISATION_ROLES,
    "host_institution",
    "managing_institution",
)
RENAMES = (
    ("host_institution", "host_structure"),
    ("managing_institution", "managing_structure"),
)

PREVIOUS_PARTICIPATION_ROLES = ("principal_investigator", "project_member", "project_manager")
PARTICIPATION_ROLES = (*PREVIOUS_PARTICIPATION_ROLES, "requester")


def _set_model_version(version: str) -> None:
    op.execute(
        sa.text(
            f"UPDATE {SCHEMA}.coa_meta SET model_version = :version, migrated_at = now() "
            "WHERE id = 1"
        ).bindparams(version=version)
    )


def _create_role_check(name: str, table: str, values: tuple[str, ...]) -> None:
    literals = ", ".join(f"'{value}'" for value in values)
    op.create_check_constraint(name, table, f"role IN ({literals})", schema=SCHEMA)


def _replace_role_check(name: str, table: str, values: tuple[str, ...]) -> None:
    op.drop_constraint(name, table, schema=SCHEMA, type_="check")
    _create_role_check(name, table, values)


def _rename_organisation_roles(renames: Sequence[tuple[str, str]]) -> None:
    """Rename every row, soft-deleted ones included; fingerprint and labels stay as they are."""
    for old, new in renames:
        op.execute(
            sa.text(
                f"UPDATE {SCHEMA}.organisation_role SET role = :new, updated_at = now() "
                "WHERE role = :old"
            ).bindparams(old=old, new=new)
        )


def upgrade() -> None:
    op.drop_constraint(ORGANISATION_ROLE_CHECK, "organisation_role", schema=SCHEMA, type_="check")
    _rename_organisation_roles(RENAMES)
    _create_role_check(ORGANISATION_ROLE_CHECK, "organisation_role", ORGANISATION_ROLES)
    _replace_role_check(PARTICIPATION_ROLE_CHECK, "participation", PARTICIPATION_ROLES)
    _set_model_version(MODEL_VERSION)


def downgrade() -> None:
    op.execute(sa.text(f"DELETE FROM {SCHEMA}.participation WHERE role = 'requester'"))
    _replace_role_check(PARTICIPATION_ROLE_CHECK, "participation", PREVIOUS_PARTICIPATION_ROLES)
    op.drop_constraint(ORGANISATION_ROLE_CHECK, "organisation_role", schema=SCHEMA, type_="check")
    _rename_organisation_roles([(new, old) for old, new in RENAMES])
    _create_role_check(ORGANISATION_ROLE_CHECK, "organisation_role", PREVIOUS_ORGANISATION_ROLES)
    _set_model_version(PREVIOUS_MODEL_VERSION)
