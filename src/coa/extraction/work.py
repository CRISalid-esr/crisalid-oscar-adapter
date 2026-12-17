"""Pending projects, work keys, attempt rows and column writes (AD-40, AD-41, AD-45, AD-48)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, and_, func, select
from sqlalchemy.dialects.postgresql import distinct_on

from coa.extraction.documents import FileVersion
from coa.extraction.hashing import sha256_of_json
from coa.extraction.records import AttemptStatus
from coa.extraction.response import ExtractionResponse
from coa.target.tables import extraction_attempt, file_version, funding, project


def work_key(config_version: str, file_version_keys: Sequence[str]) -> str:
    """SHA-256 of the canonical JSON of the configuration version and the file version set."""
    return sha256_of_json({"config": config_version, "files": sorted(file_version_keys)})


@dataclass(frozen=True)
class PendingProject:
    source_key: str
    name: str
    acronym: str | None
    never_extracted: bool
    file_versions: tuple[FileVersion, ...]
    """Newest upload first, nulls last, then by `source_key` (AD-44)."""
    file_version_keys: tuple[str, ...]
    """The sorted set the work key hashes."""
    work_key: str
    retried: bool = False
    """True when only `--retry-rejected` made the project pending (AD-40)."""


def _in_scope(conn: Connection, source_system: str, document_types: Sequence[str]) -> list[Any]:
    """Live projects with their live in-scope file versions on live fundings."""
    query = (
        select(
            project.c.source_key.label("project_key"),
            project.c.name,
            project.c.acronym,
            project.c.extracted_at,
            file_version.c.source_key,
            file_version.c.file_name,
            file_version.c.source_path,
            file_version.c.source_document_type_label,
            file_version.c.uploaded_at,
        )
        .select_from(
            project.join(
                funding,
                and_(
                    funding.c.source_system == project.c.source_system,
                    funding.c.project_key == project.c.source_key,
                ),
            ).join(
                file_version,
                and_(
                    file_version.c.source_system == funding.c.source_system,
                    file_version.c.funding_key == funding.c.source_key,
                ),
            )
        )
        .where(
            project.c.source_system == source_system,
            project.c.deleted_at.is_(None),
            funding.c.deleted_at.is_(None),
            file_version.c.deleted_at.is_(None),
            file_version.c.source_document_type_id.in_(list(document_types)),
        )
        .order_by(
            project.c.source_key,
            file_version.c.uploaded_at.desc().nulls_last(),
            file_version.c.source_key,
        )
    )
    return list(conn.execute(query))


def _latest_attempts(conn: Connection, source_system: str) -> dict[str, tuple[str, str]]:
    """Per project, the work key and status of its latest attempt."""
    query = (
        select(
            extraction_attempt.c.project_key,
            extraction_attempt.c.work_key,
            extraction_attempt.c.status,
        )
        .where(extraction_attempt.c.source_system == source_system)
        .order_by(
            extraction_attempt.c.project_key,
            extraction_attempt.c.created_at.desc(),
            extraction_attempt.c.id.desc(),
        )
        .ext(distinct_on(extraction_attempt.c.project_key))
    )
    return {row.project_key: (row.work_key, row.status) for row in conn.execute(query)}


def pending_projects(
    conn: Connection,
    source_system: str,
    document_types: Sequence[str],
    config_version: str,
    retry_rejected: bool = False,
) -> list[PendingProject]:
    """Projects whose work key differs from their latest attempt's, or with no attempt.

    WHERE `retry_rejected`, a project whose latest attempt is `rejected` at its current work
    key is pending too, marked `retried` (AD-40). Projects never extracted come first, then
    by `source_key`. A project with no live in-scope file version has no work.
    """
    grouped: dict[str, list[Any]] = {}
    for row in _in_scope(conn, source_system, document_types):
        grouped.setdefault(row.project_key, []).append(row)
    latest = _latest_attempts(conn, source_system)

    pending: list[PendingProject] = []
    for key, rows in grouped.items():
        keys = tuple(sorted(row.source_key for row in rows))
        current = work_key(config_version, keys)
        retried = False
        last = latest.get(key)
        if last is not None and last[0] == current:
            if not (retry_rejected and last[1] == "rejected"):
                continue
            retried = True
        first = rows[0]
        pending.append(
            PendingProject(
                source_key=key,
                name=first.name,
                acronym=first.acronym,
                never_extracted=first.extracted_at is None,
                file_versions=tuple(
                    FileVersion(
                        source_key=row.source_key,
                        file_name=row.file_name,
                        source_path=row.source_path,
                        type_label=row.source_document_type_label,
                        uploaded_at=row.uploaded_at,
                    )
                    for row in rows
                ),
                file_version_keys=keys,
                work_key=current,
                retried=retried,
            )
        )
    pending.sort(key=lambda p: (not p.never_extracted, p.source_key))
    return pending


@dataclass(frozen=True)
class Attempt:
    """What an attempt row records besides its status."""

    source_system: str
    project: PendingProject
    config_version: str
    run_id: UUID


def _insert_attempt(
    conn: Connection, attempt: Attempt, status: AttemptStatus, reason: str | None
) -> None:
    conn.execute(
        extraction_attempt.insert().values(
            source_system=attempt.source_system,
            project_key=attempt.project.source_key,
            work_key=attempt.project.work_key,
            config_version=attempt.config_version,
            file_version_keys=list(attempt.project.file_version_keys),
            status=status,
            retried=attempt.project.retried,
            reason=reason,
            run_id=attempt.run_id,
        )
    )


def _live(attempt: Attempt) -> Any:
    return and_(
        project.c.source_system == attempt.source_system,
        project.c.source_key == attempt.project.source_key,
        project.c.deleted_at.is_(None),
    )


def write_extraction(
    conn: Connection,
    attempt: Attempt,
    response: ExtractionResponse,
    model: str,
    prompt_version: str,
    extracted_at: datetime,
) -> bool:
    """Set the seven extraction columns and `updated_at`, then insert a `written` attempt.

    Returns False, having written nothing, when the project row is soft-deleted. The caller
    holds the transaction.
    """
    updated = conn.execute(
        project.update()
        .where(_live(attempt))
        .values(
            public_description=response.public_description,
            internal_description=response.internal_description,
            generated_description=response.generated_description,
            extraction_source_keys=list(attempt.project.file_version_keys),
            extraction_model=model,
            extraction_prompt_version=prompt_version,
            extracted_at=extracted_at,
            updated_at=func.now(),
        )
        .returning(project.c.id)
    ).first()
    if updated is None:
        return False
    _insert_attempt(conn, attempt, "written", None)
    return True


def record_failure(
    conn: Connection, attempt: Attempt, status: AttemptStatus, reason: str | None
) -> bool:
    """Insert a `rejected` or `no_text` attempt; no project column changes (AD-48).

    Returns False, having written nothing, when the project row is soft-deleted.
    """
    found = conn.execute(select(project.c.id).where(_live(attempt)).with_for_update()).first()
    if found is None:
        return False
    _insert_attempt(conn, attempt, status, reason)
    return True
