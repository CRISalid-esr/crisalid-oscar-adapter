"""`generate()`: the per-project loop of `coa extract generate`.

For each pending project, up to the run cap (AD-45): read its documents, call the model once
unless no document has text, validate the answer, write the record file, then write the
database in one transaction (AD-47, AD-48). A timed-out or refused call rejects the project
and the run continues; an unavailable ILaaS raises `ModelUnavailable` (AD-46). That, any other
model call error, a record file error or a database error propagates, so the caller fails the
run; the project in progress then has no attempt row (AD-41). `RunCounts` is filled in place,
so the caller writes it on success and on failure (AD-24).
"""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from langchain_core.language_models import BaseChatModel
from sqlalchemy import Engine

from coa.extraction.config import ExtractionConfig
from coa.extraction.documents import (
    Document,
    KreuzbergExtractor,
    Limits,
    TextExtractor,
    build_documents,
    read_project_documents,
)
from coa.extraction.llm import (
    LLMJsonError,
    ModelCallFailed,
    ModelUnavailable,
    StructuredLLM,
    bad_call_reason,
    classify_call_error,
    describe_call_error,
    is_call_error,
)
from coa.extraction.records import AttemptStatus, build_attempt, record_path, write_record
from coa.extraction.response import ResponseRejected, ValidResponse, validate_response
from coa.extraction.settings import ExtractionSettings
from coa.extraction.work import (
    Attempt,
    PendingProject,
    pending_projects,
    record_failure,
    write_extraction,
)


@dataclass
class RunCounts:
    """`run.counts` of `coa extract generate` (AD-24)."""

    files_processed: int = 0
    """File versions opened, a zip as one, the interrupted project included."""
    projects_written: int = 0
    projects_rejected: int = 0
    projects_no_text: int = 0
    projects_pending: int = 0
    """Selected projects not finished: capped, never started, or interrupted."""

    def file_opened(self) -> None:
        self.files_processed += 1

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


@dataclass(frozen=True)
class Outcome:
    status: AttemptStatus
    documents: list[Document]
    reason: str | None = None
    llm_output: str | None = None
    valid: ValidResponse | None = None


def _extract(
    project: PendingProject,
    config: ExtractionConfig,
    llm: StructuredLLM,
    extractor: TextExtractor,
    limits: Limits,
    counts: RunCounts,
) -> Outcome:
    documents = read_project_documents(
        project.file_versions, extractor, limits, on_open=counts.file_opened
    )
    value, documents = build_documents(documents, config.max_input_chars)
    if not value:
        return Outcome("no_text", documents, reason="no document yields text")
    prompt = config.render(value, project.name, project.acronym)
    try:
        answer = llm.json(prompt)
    except LLMJsonError as error:
        return Outcome("rejected", documents, reason=str(error), llm_output=error.answer)
    except Exception as error:
        kind = classify_call_error(error)
        if kind == "bad_call":
            return Outcome("rejected", documents, reason=bad_call_reason(error))
        if kind == "unavailable":
            raise ModelUnavailable(f"ILaaS unavailable: {describe_call_error(error)}") from None
        if is_call_error(error):
            raise ModelCallFailed(f"model call failed: {describe_call_error(error)}") from None
        raise
    try:
        valid = validate_response(
            answer.data, config.generated_languages, config.generated_max_chars
        )
    except ResponseRejected as error:
        return Outcome("rejected", documents, reason=str(error), llm_output=answer.text)
    return Outcome("written", documents, llm_output=answer.text, valid=valid)


def generate(
    engine: Engine,
    settings: ExtractionSettings,
    config: ExtractionConfig,
    chat_model: BaseChatModel,
    run_id: UUID,
    log: Any,
    counts: RunCounts,
    extractor: TextExtractor | None = None,
    retry_rejected: bool = False,
) -> int:
    """Process pending projects up to the run cap; return how many got an attempt row.

    `counts` is updated as the run goes, so it holds the outcome when this raises.
    """
    extractor = extractor or KreuzbergExtractor()
    llm = StructuredLLM(chat_model, retries=config.json_retries)
    limits = Limits(settings.extract_max_file_bytes, settings.extract_max_unzipped_bytes)
    with engine.connect() as conn:
        pending = pending_projects(
            conn,
            settings.source_system,
            settings.extract_document_types,
            config.config_version,
            retry_rejected=retry_rejected,
        )
    selected = pending[: settings.extract_max_projects_per_run]
    counts.projects_pending = len(pending)
    log.info(
        "extraction planned",
        projects_pending=len(pending),
        projects_this_run=len(selected),
        projects_retried=sum(1 for p in pending if p.retried),
    )

    processed = 0
    for project in selected:
        status = _process(
            engine, settings, config, llm, extractor, limits, counts, project, run_id, log
        )
        counts.projects_pending -= 1
        if status is None:
            continue
        processed += 1
        if status == "written":
            counts.projects_written += 1
        elif status == "rejected":
            counts.projects_rejected += 1
        else:
            counts.projects_no_text += 1
    return processed


def _process(
    engine: Engine,
    settings: ExtractionSettings,
    config: ExtractionConfig,
    llm: StructuredLLM,
    extractor: TextExtractor,
    limits: Limits,
    counts: RunCounts,
    project: PendingProject,
    run_id: UUID,
    log: Any,
) -> AttemptStatus | None:
    """The attempt status, or `None` when the project was deleted during the run."""
    plog = log.bind(project_key=project.source_key)
    outcome = _extract(project, config, llm, extractor, limits, counts)
    extracted_at = datetime.now(UTC)
    result = None
    truncated: tuple[str, ...] = ()
    if outcome.valid is not None:
        result = outcome.valid.response.model_dump()
        truncated = outcome.valid.truncated_generated

    attempt_record = build_attempt(
        source_system=settings.source_system,
        project_key=project.source_key,
        project_name=project.name,
        status=outcome.status,
        reason=outcome.reason,
        run_id=run_id,
        extracted_at=extracted_at,
        model=config.model,
        prompt_version=config.prompt_version,
        config_version=config.config_version,
        work_key=project.work_key,
        documents=outcome.documents,
        llm_output=outcome.llm_output,
        result=result,
        truncated_generated=truncated,
    )
    path = record_path(settings.extract_output_dir, settings.source_system, project.source_key)
    write_record(path, attempt_record, plog)

    attempt = Attempt(settings.source_system, project, config.config_version, run_id)
    with engine.connect() as conn, conn.begin() as transaction:
        if outcome.valid is not None:
            done = write_extraction(
                conn,
                attempt,
                outcome.valid.response,
                config.model,
                config.prompt_version,
                extracted_at,
            )
        else:
            done = record_failure(conn, attempt, outcome.status, outcome.reason)
        if not done:
            transaction.rollback()
            plog.info("project skipped", reason="project deleted during the run")
            return None

    plog.info(
        f"project {outcome.status}",
        status=outcome.status,
        reason=outcome.reason,
        retried=project.retried,
        documents={
            status: sum(1 for d in outcome.documents if d.status == status)
            for status in sorted({d.status for d in outcome.documents})
        },
        truncated_generated=list(truncated),
    )
    return outcome.status
