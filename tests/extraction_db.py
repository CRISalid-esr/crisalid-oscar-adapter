"""SQL seeding of `coa.project`, `coa.funding` and `coa.file_version` rows for extraction tests.

Rows are synthetic (INV-4); `fingerprint` is a placeholder, as no refresh compares them.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import Connection, Engine, func, select, text

from coa.target.tables import extraction_attempt, file_version, funding, project

FINGERPRINT = "0" * 64
TYPE_ID = "25"
TYPE_LABEL = "Dossier déposé"


def add_project(
    conn: Connection,
    system: str,
    key: str,
    name: str,
    *,
    description: str | None = "Oscar description",
    deleted: bool = False,
) -> None:
    conn.execute(
        project.insert().values(
            source_system=system,
            source_key=key,
            kind="project",
            name=name,
            description=description,
            fingerprint=FINGERPRINT,
            deleted_at=func.now() if deleted else None,
        )
    )


def add_funding(
    conn: Connection, system: str, key: str, project_key: str, *, deleted: bool = False
) -> None:
    conn.execute(
        funding.insert().values(
            source_system=system,
            source_key=key,
            project_key=project_key,
            fingerprint=FINGERPRINT,
            deleted_at=func.now() if deleted else None,
        )
    )


def add_file(
    conn: Connection,
    system: str,
    key: str,
    funding_key: str,
    source_path: str,
    *,
    file_name: str | None = None,
    type_id: str = TYPE_ID,
    type_label: str = TYPE_LABEL,
    mime_type: str = "application/octet-stream",
    uploaded_at: datetime | None = None,
    deleted: bool = False,
) -> None:
    conn.execute(
        file_version.insert().values(
            source_system=system,
            source_key=key,
            funding_key=funding_key,
            source_path=source_path,
            file_name=file_name or source_path.rsplit("/", 1)[-1],
            mime_type=mime_type,
            source_document_type_id=type_id,
            source_document_type_label=type_label,
            uploaded_at=uploaded_at,
            fingerprint=FINGERPRINT,
            deleted_at=func.now() if deleted else None,
        )
    )


def project_row(engine: Engine, system: str, key: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            select(project).where(project.c.source_system == system, project.c.source_key == key)
        ).one()


def attempts(engine: Engine, key: str | None = None) -> list[Any]:
    """Attempt rows, oldest first."""
    query = select(extraction_attempt).order_by(extraction_attempt.c.id)
    if key is not None:
        query = query.where(extraction_attempt.c.project_key == key)
    with engine.connect() as conn:
        return list(conn.execute(query))


def soft_delete_project(engine: Engine, system: str, key: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "update coa.project set deleted_at = now() "
                "where source_system = :s and source_key = :k"
            ),
            {"s": system, "k": key},
        )
