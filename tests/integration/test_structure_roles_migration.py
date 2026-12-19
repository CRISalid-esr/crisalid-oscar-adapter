"""Migration 0006: structure role names and the `requester` role (E05-REQ-01 to -04, AD-51).

Rows here are synthetic test values (INV-4). The parent rows mirror `MINIMAL_ROWS` of
`test_target_tables.py` on purpose, so this test does not follow later changes to it.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from coa.target.version import TARGET_MODEL_VERSION
from tests.conftest import TargetDatabase

SYSTEM = "test-system"
FINGERPRINT = "f" * 64
OLD = datetime(2020, 1, 1, tzinfo=UTC)

PARENTS = (
    "insert into coa.organisation (source_system, source_key, fingerprint) "
    "values (:s, 'oscar:organization:1', :f)",
    "insert into coa.person (source_system, source_key, fingerprint) "
    "values (:s, 'oscar:person:1', :f)",
    "insert into coa.project (source_system, source_key, fingerprint, kind, name) "
    "values (:s, 'oscar:project:1', :f, 'project', 'Project')",
)

INSERT_ORGANISATION_ROLE = text(
    "insert into coa.organisation_role (source_system, source_key, fingerprint, project_key, "
    "organisation_key, role, source_role_label, created_at, updated_at, deleted_at) "
    "values (:s, :key, :f, 'oscar:project:1', 'oscar:organization:1', :role, :label, "
    ":old, :old, :deleted)"
)

INSERT_PARTICIPATION = text(
    "insert into coa.participation (source_system, source_key, fingerprint, project_key, "
    "person_key, role, created_at, updated_at) "
    "values (:s, :key, :f, 'oscar:project:1', 'oscar:person:1', :role, :old, :old)"
)

SEEDED = [
    ("oscar:activityorganization:1", "host_institution", "Composante responsable", None),
    ("oscar:activityorganization:2", "host_institution", "Composante responsable", OLD),
    ("oscar:activityorganization:3", "managing_institution", "Composante de gestion", None),
    ("oscar:activityorganization:4", "managing_institution", "Tutelle gestionnaire", OLD),
    ("oscar:activityorganization:5", "funder", "Financeur", None),
]
"""Source key, role at 0005, Oscar label, `deleted_at`."""

RENAMED = {"host_institution": "host_structure", "managing_institution": "managing_structure"}


def _seed_parents(engine: Engine) -> None:
    with engine.begin() as conn:
        for statement in PARENTS:
            conn.execute(text(statement), {"s": SYSTEM, "f": FINGERPRINT})


def _organisation_roles(engine: Engine) -> dict[str, dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "select source_key, role, source_role_label, fingerprint, updated_at, deleted_at "
                "from coa.organisation_role"
            )
        ).mappings()
        return {row["source_key"]: dict(row) for row in rows}


def _model_version(engine: Engine) -> str:
    with engine.connect() as conn:
        version: str = conn.execute(text("select model_version from coa.coa_meta")).scalar_one()
        return version


def _head(engine: Engine) -> str:
    with engine.connect() as conn:
        head: str = conn.execute(
            text("select version_num from coa_internal.alembic_version")
        ).scalar_one()
        return head


@pytest.fixture
def owner(target_db: TargetDatabase) -> Iterator[Engine]:
    engine = target_db.owner_engine()
    yield engine
    engine.dispose()


# E05-REQ-02, E05-REQ-04, AD-51: old rows renamed in place, live and soft-deleted
def test_upgrade_renames_old_rows(target_db: TargetDatabase, owner: Engine) -> None:
    target_db.upgrade("0005")
    _seed_parents(owner)
    with owner.begin() as conn:
        for key, role, label, deleted in SEEDED:
            conn.execute(
                INSERT_ORGANISATION_ROLE,
                {
                    "s": SYSTEM,
                    "key": key,
                    "f": FINGERPRINT,
                    "role": role,
                    "label": label,
                    "old": OLD,
                    "deleted": deleted,
                },
            )

    target_db.upgrade("0006")

    rows = _organisation_roles(owner)
    assert not {"host_institution", "managing_institution"} & {r["role"] for r in rows.values()}
    for key, role, label, deleted in SEEDED:
        row = rows[key]
        assert row["fingerprint"] == FINGERPRINT
        assert row["source_role_label"] == label
        assert row["deleted_at"] == deleted
        if role in RENAMED:
            assert row["role"] == RENAMED[role]
            assert row["updated_at"] > OLD
        else:
            assert row["role"] == role
            assert row["updated_at"] == OLD
    assert _model_version(owner) == TARGET_MODEL_VERSION == "0.3.0"
    assert _head(owner) == "0006"


# E05-REQ-01, E05-REQ-03, AD-15: the head checks refuse the old names and take the new roles
def test_head_checks(target_db: TargetDatabase, owner: Engine) -> None:
    target_db.upgrade()
    _seed_parents(owner)
    params = {"s": SYSTEM, "f": FINGERPRINT, "old": OLD, "deleted": None, "label": None}
    with owner.begin() as conn:
        conn.execute(
            INSERT_ORGANISATION_ROLE,
            {**params, "key": "oscar:activityorganization:1", "role": "host_structure"},
        )
        conn.execute(
            INSERT_ORGANISATION_ROLE,
            {**params, "key": "oscar:activityorganization:2", "role": "managing_structure"},
        )
        conn.execute(
            INSERT_PARTICIPATION, {**params, "key": "oscar:participation:1", "role": "requester"}
        )
    for number, old_role in enumerate(("host_institution", "managing_institution"), start=3):
        with (
            owner.begin() as conn,
            pytest.raises(IntegrityError, match="organisation_role_role_check"),
        ):
            conn.execute(
                INSERT_ORGANISATION_ROLE,
                {**params, "key": f"oscar:activityorganization:{number}", "role": old_role},
            )


# AD-51: the downgrade deletes requesters, renames back and restores 0.2.0
def test_downgrade_to_0005(target_db: TargetDatabase, owner: Engine) -> None:
    target_db.upgrade("0006")
    _seed_parents(owner)
    params = {"s": SYSTEM, "f": FINGERPRINT, "old": OLD}
    with owner.begin() as conn:
        conn.execute(
            INSERT_PARTICIPATION, {**params, "key": "oscar:participation:1", "role": "requester"}
        )
        conn.execute(
            INSERT_PARTICIPATION,
            {**params, "key": "oscar:participation:2", "role": "principal_investigator"},
        )
        conn.execute(
            INSERT_ORGANISATION_ROLE,
            {
                **params,
                "key": "oscar:activityorganization:1",
                "role": "host_structure",
                "label": "Composante responsable",
                "deleted": None,
            },
        )

    target_db.downgrade("0005")

    with owner.connect() as conn:
        participations = conn.execute(text("select source_key, role from coa.participation")).all()
    assert [tuple(r) for r in participations] == [
        ("oscar:participation:2", "principal_investigator")
    ]
    row = _organisation_roles(owner)["oscar:activityorganization:1"]
    assert row["role"] == "host_institution"
    assert row["updated_at"] > OLD
    assert row["fingerprint"] == FINGERPRINT
    assert _model_version(owner) == "0.2.0"
    assert _head(owner) == "0005"
    with (
        owner.begin() as conn,
        pytest.raises(IntegrityError, match="participation_role_check"),
    ):
        conn.execute(
            INSERT_PARTICIPATION, {**params, "key": "oscar:participation:3", "role": "requester"}
        )
