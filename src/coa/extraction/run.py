"""`generate()`: the per-project loop of `coa extract generate`.

For each pending project: read its documents, call the model once unless no document has
text, validate the answer, write the record file, then write the database in one transaction
(AD-47, AD-48). Any model call error, record file error or database error propagates, so the
caller fails the run; the project in progress then has no attempt row.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from langchain_core.language_models import BaseChatModel
from sqlalchemy import Engine

from coa.extraction.config import ExtractionConfig
from coa.extraction.documents import (
    Document,
    KreuzbergExtractor,
    TextExtractor,
    build_documents,
    read_documents,
)
from coa.extraction.llm import LLMJsonError, StructuredLLM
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
) -> Outcome:
    documents = read_documents(project.file_versions, extractor)
    value, documents = build_documents(documents, config.max_input_chars)
    if not value:
        return Outcome("no_text", documents, reason="no document yields text")
    prompt = config.render(value, project.name, project.acronym)
    try:
        answer = llm.json(prompt)
    except LLMJsonError as error:
        return Outcome("rejected", documents, reason=str(error), llm_output=error.answer)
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
    extractor: TextExtractor | None = None,
) -> int:
    """Process every pending project; return how many got an attempt row."""
    extractor = extractor or KreuzbergExtractor()
    llm = StructuredLLM(chat_model, retries=config.json_retries)
    with engine.connect() as conn:
        pending = pending_projects(
            conn,
            settings.source_system,
            settings.extract_document_types,
            config.config_version,
        )
    log.info("extraction planned", projects_pending=len(pending))

    processed = 0
    for project in pending:
        if _process(engine, settings, config, llm, extractor, project, run_id, log):
            processed += 1
    return processed


def _process(
    engine: Engine,
    settings: ExtractionSettings,
    config: ExtractionConfig,
    llm: StructuredLLM,
    extractor: TextExtractor,
    project: PendingProject,
    run_id: UUID,
    log: Any,
) -> bool:
    plog = log.bind(project_key=project.source_key)
    outcome = _extract(project, config, llm, extractor)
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
            return False

    plog.info(
        f"project {outcome.status}",
        status=outcome.status,
        reason=outcome.reason,
        documents={
            status: sum(1 for d in outcome.documents if d.status == status)
            for status in sorted({d.status for d in outcome.documents})
        },
        truncated_generated=list(truncated),
    )
    return True
