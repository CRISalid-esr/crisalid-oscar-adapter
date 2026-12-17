"""The `coa` command line (AD-5).

`coa refresh` exit codes: 0 success, or skipped because another `coa refresh` holds the lock;
1 refresh failed (plugin error, invalid snapshot, delete guard, write error, target
unreachable); 2 configuration error (missing or invalid setting, unknown plugin).

`coa extract generate` exit codes: 0 success, or skipped because another `coa extract
generate` holds the lock; 1 failed (ILaaS unavailable, other model call error, record file or
database error, target unreachable); 2 configuration error (missing or invalid setting,
invalid prompt template), before any database connection or model call. A timed-out or
refused model call rejects its project and the run goes on.

Every log line is one JSON object on stdout carrying the run's `run_id` (E02-REQ-24). Each
command holds its own advisory lock on one dedicated connection (AD-25) and records itself in
`coa_internal.run`, in short transactions of its own (AD-24).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final, Literal, NoReturn
from uuid import UUID, uuid4

import structlog
import typer
from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Connection, Engine, Executable, create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool
from structlog.contextvars import bind_contextvars, clear_contextvars, merge_contextvars

from coa.oscar import OscarSettings, oscar_session
from coa.plugins import PluginFactory, TargetSnapshot, UnknownPluginError, load_plugin
from coa.sync import (
    DeleteGuardError,
    InvalidSnapshotError,
    RefreshCounts,
    SyncSettings,
    apply_plan,
    plan_refresh,
)
from coa.target.settings import TargetConnectionSettings
from coa.target.tables import run as run_table

EXIT_FAILED = 1
EXIT_CONFIGURATION = 2

REFRESH_COMMAND: Final = "refresh"
REFRESH_LOCK_KEY: Final = 7165052435824993906
"""Advisory lock key of `coa refresh`: `b"coa:refr"` as a big-endian integer (AD-25)."""

EXTRACT_GENERATE_COMMAND: Final = "extract generate"
EXTRACT_LOCK_KEY: Final = 7165052435608138855
"""Advisory lock key of `coa extract generate`: `b"coa:extg"` as a big-endian integer."""

app = typer.Typer(name="coa", help="crisalid-oscar-adapter commands.", add_completion=False)
extract_app = typer.Typer(name="extract", help="LLM extraction of the project description.")
app.add_typer(extract_app)


class RefreshSettings(BaseSettings):
    """Read from `COA_`-prefixed environment variables and an optional `.env` file."""

    model_config = SettingsConfigDict(env_prefix="COA_", env_file=".env", extra="ignore")

    institution: str
    """Entry-point name of the institution plugin in group `coa.institutions`."""


@app.callback()
def main() -> None:
    """crisalid-oscar-adapter commands."""


def _setting_names(settings_class: type[BaseSettings], error: ValidationError) -> list[str]:
    prefix = str(settings_class.model_config.get("env_prefix", ""))
    return [
        f"{prefix}{'_'.join(str(part) for part in item['loc'])}".upper() for item in error.errors()
    ]


def _read_settings[S: BaseSettings](
    settings_class: type[S], problems: list[str], log: Any
) -> S | None:
    try:
        return settings_class()
    except ValidationError as error:
        names = _setting_names(settings_class, error)
        for name, item in zip(names, error.errors(), strict=True):
            log.error("invalid setting", setting=name, problem=item["msg"])
        problems.extend(names)
        return None


def _counts(counts: RefreshCounts) -> dict[str, dict[str, int]]:
    return {
        table: {
            "created": c.created,
            "updated": c.updated,
            "deleted": c.deleted,
            "restored": c.restored,
        }
        for table, c in counts.items()
    }


def _configure_logging() -> None:
    """JSON lines on stdout, carrying the context variables (`run_id`)."""
    structlog.configure(
        processors=[
            merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        # Resolves sys.stdout when each logger is created, so a test runner captures it.
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )


def _message(error: BaseException) -> str:
    if isinstance(error, SQLAlchemyError):
        return str(getattr(error, "orig", None) or error)
    return str(error)


def _error_text(error: BaseException) -> str:
    """The run row's `error`: exception class and message only."""
    return f"{type(error).__name__}: {_message(error)}"


def _database_error(log: Any, error: SQLAlchemyError, applied: RefreshCounts) -> NoReturn:
    log.error(
        "database error",
        error_class=type(error).__name__,
        message=_message(error),
        applied=_counts(applied),
    )
    raise typer.Exit(EXIT_FAILED) from None


type _Status = Literal["succeeded", "failed"]


@dataclass(frozen=True)
class _RunRow:
    """Writes of one run row, each in its own short transaction on a fresh connection.

    IF a write fails, THEN it logs `database error` and exits 1.
    """

    engine: Engine
    id: UUID
    command: str
    institution: str | None
    source_system: str
    log: Any

    def _write(self, statements: Sequence[Executable]) -> None:
        try:
            with self.engine.begin() as conn:
                for statement in statements:
                    conn.execute(statement)
        except SQLAlchemyError as error:
            _database_error(self.log, error, {})

    def _insert(self, status: str, **values: Any) -> Executable:
        return run_table.insert().values(
            id=self.id,
            command=self.command,
            institution=self.institution,
            source_system=self.source_system,
            started_at=func.now(),
            status=status,
            **values,
        )

    def skip(self) -> None:
        self._write([self._insert("skipped", ended_at=func.now())])

    def start(self) -> None:
        """Mark older running rows of this command abandoned, then insert this run as running."""
        abandon = (
            run_table.update()
            .where(run_table.c.command == self.command, run_table.c.status == "running")
            .values(status="abandoned")
        )
        self._write([abandon, self._insert("running")])

    def finish(
        self,
        status: _Status,
        applied: RefreshCounts,
        error: BaseException | None = None,
        counts: dict[str, int] | None = None,
    ) -> None:
        """Set the outcome. Totals and `counts` stay null and `{}` when nothing was applied.

        `counts`, when given, is written as `run.counts` as it is, and the totals stay null
        (`coa extract generate`, AD-24).
        """
        values: dict[str, Any] = {
            "status": status,
            "ended_at": func.now(),
            "error": None if error is None else _error_text(error),
        }
        if counts is not None:
            values["counts"] = counts
        if applied:
            values |= {
                "counts": _counts(applied),
                "created": sum(c.created for c in applied.values()),
                "updated": sum(c.updated for c in applied.values()),
                "deleted": sum(c.deleted for c in applied.values()),
                "restored": sum(c.restored for c in applied.values()),
            }
        self._write([run_table.update().where(run_table.c.id == self.id).values(**values)])


@app.command()
def refresh() -> None:
    """Read the institution's Oscar scope and write it to the target tables."""
    run_id = uuid4()
    _configure_logging()
    clear_contextvars()
    bind_contextvars(run_id=str(run_id))
    log = structlog.get_logger("coa.refresh")

    problems: list[str] = []
    refresh_settings = _read_settings(RefreshSettings, problems, log)
    sync_settings = _read_settings(SyncSettings, problems, log)
    oscar_settings = _read_settings(OscarSettings, problems, log)
    target_settings = _read_settings(TargetConnectionSettings, problems, log)
    if (
        refresh_settings is None
        or sync_settings is None
        or oscar_settings is None
        or target_settings is None
    ):
        log.error("configuration error", settings=problems)
        raise typer.Exit(EXIT_CONFIGURATION)

    institution = refresh_settings.institution
    log = log.bind(institution=institution, source_system=sync_settings.source_system)
    try:
        factory = load_plugin(institution)
    except UnknownPluginError as error:
        log.error("unknown plugin", plugin=error.name, message=str(error))
        raise typer.Exit(EXIT_CONFIGURATION) from None
    except Exception as error:
        log.error("plugin load failed", error_class=type(error).__name__, message=str(error))
        raise typer.Exit(EXIT_FAILED) from None

    try:
        engine = create_engine(target_settings.target_database_url, poolclass=NullPool)
    except SQLAlchemyError as error:
        _database_error(log, error, {})
    row = _RunRow(engine, run_id, REFRESH_COMMAND, institution, sync_settings.source_system, log)
    try:
        try:
            lock = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        except SQLAlchemyError as error:
            log.error(
                "target unreachable", error_class=type(error).__name__, message=_message(error)
            )
            raise typer.Exit(EXIT_FAILED) from None
        try:
            if not _try_lock(lock, REFRESH_LOCK_KEY, log):
                row.skip()
                log.info("refresh skipped", reason="another coa refresh holds the lock")
                return
            try:
                row.start()
                _refresh_locked(factory, oscar_settings, sync_settings, engine, row, log)
            finally:
                _unlock(lock, REFRESH_LOCK_KEY, log)
        finally:
            lock.close()
    finally:
        engine.dispose()


def _try_lock(lock: Connection, key: int, log: Any) -> bool:
    try:
        return bool(lock.scalar(select(func.pg_try_advisory_lock(key))))
    except SQLAlchemyError as error:
        _database_error(log, error, {})


def _unlock(lock: Connection, key: int, log: Any) -> None:
    """Release the lock; closing the connection releases it too, so a failure only warns."""
    try:
        lock.scalar(select(func.pg_advisory_unlock(key)))
    except SQLAlchemyError as error:
        log.warning(
            "lock release failed", error_class=type(error).__name__, message=_message(error)
        )


def _refresh_locked(
    factory: PluginFactory,
    oscar_settings: OscarSettings,
    sync_settings: SyncSettings,
    engine: Engine,
    row: _RunRow,
    log: Any,
) -> None:
    """Transform, plan and apply while holding the lock; record the outcome on `row`."""
    # No schema coa write happens before transform returns (E02-REQ-08).
    try:
        plugin = factory()
        with oscar_session(oscar_settings) as session:
            snapshot = plugin.transform(session)
        if not isinstance(snapshot, TargetSnapshot):
            raise TypeError(f"transform returned {type(snapshot).__name__}, not TargetSnapshot")
    except Exception as error:
        log.error("transform failed", error_class=type(error).__name__, message=str(error))
        row.finish("failed", {}, error)
        raise typer.Exit(EXIT_FAILED) from None

    applied: RefreshCounts = {}

    def on_progress(counts: RefreshCounts) -> None:
        applied.update(counts)
        log.info("transaction committed", applied=_counts(counts))

    try:
        with engine.connect() as conn:
            plan = plan_refresh(
                snapshot, conn, sync_settings.source_system, sync_settings.max_delete_ratio
            )
        log.info("refresh planned", planned=_counts(plan.planned))
        counts = apply_plan(plan, engine, on_progress)
    except InvalidSnapshotError as error:
        log.error("invalid snapshot", error_class=type(error).__name__, message=str(error))
        row.finish("failed", applied, error)
        raise typer.Exit(EXIT_FAILED) from None
    except DeleteGuardError as error:
        log.error(
            "delete guard",
            error_class=type(error).__name__,
            message=str(error),
            ratios=error.ratios,
            max_delete_ratio=sync_settings.max_delete_ratio,
        )
        row.finish("failed", applied, error)
        raise typer.Exit(EXIT_FAILED) from None
    except SQLAlchemyError as error:
        log.error(
            "database error",
            error_class=type(error).__name__,
            message=_message(error),
            applied=_counts(applied),
        )
        row.finish("failed", applied, error)
        raise typer.Exit(EXIT_FAILED) from None
    except Exception as error:
        log.error(
            "refresh failed",
            error_class=type(error).__name__,
            message=str(error),
            applied=_counts(applied),
        )
        row.finish("failed", applied, error)
        raise typer.Exit(EXIT_FAILED) from None

    row.finish("succeeded", counts)
    log.info("refresh succeeded", applied=_counts(counts))


@extract_app.command("generate")
def extract_generate(
    retry_rejected: bool = typer.Option(
        False,
        "--retry-rejected",
        help="Also process projects whose latest attempt is rejected at their current work key.",
    ),
) -> None:
    """Extract the descriptions of pending projects from their documents and write them."""
    # Imported here, so `coa refresh` loads neither coa.extraction nor the LLM client (INV-10).
    from coa.extraction import llm as extraction_llm
    from coa.extraction.config import TemplateError, load_config
    from coa.extraction.run import RunCounts, generate
    from coa.extraction.settings import ExtractionSettings, LLMSettings

    run_id = uuid4()
    _configure_logging()
    clear_contextvars()
    bind_contextvars(run_id=str(run_id))
    log = structlog.get_logger("coa.extract")

    problems: list[str] = []
    settings = _read_settings(ExtractionSettings, problems, log)
    llm_settings = _read_settings(LLMSettings, problems, log)
    if settings is None or llm_settings is None:
        log.error("configuration error", settings=problems)
        raise typer.Exit(EXIT_CONFIGURATION)
    log = log.bind(source_system=settings.source_system)
    try:
        config = load_config(settings, llm_settings)
    except TemplateError as error:
        log.error("configuration error", problem=str(error))
        raise typer.Exit(EXIT_CONFIGURATION) from None
    try:
        chat_model = extraction_llm.build_chat_model(llm_settings)
    except Exception as error:
        log.error("configuration error", error_class=type(error).__name__, problem=str(error))
        raise typer.Exit(EXIT_CONFIGURATION) from None

    try:
        engine = create_engine(settings.target_database_url, poolclass=NullPool)
    except SQLAlchemyError as error:
        _database_error(log, error, {})
    row = _RunRow(engine, run_id, EXTRACT_GENERATE_COMMAND, None, settings.source_system, log)
    try:
        try:
            lock = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        except SQLAlchemyError as error:
            log.error(
                "target unreachable", error_class=type(error).__name__, message=_message(error)
            )
            raise typer.Exit(EXIT_FAILED) from None
        try:
            if not _try_lock(lock, EXTRACT_LOCK_KEY, log):
                row.skip()
                log.info(
                    "extract generate skipped",
                    reason="another coa extract generate holds the lock",
                )
                return
            try:
                row.start()
                log.info(
                    "extract generate started",
                    model=config.model,
                    prompt_version=config.prompt_version,
                    config_version=config.config_version,
                    retry_rejected=retry_rejected,
                )
                counts = RunCounts()
                try:
                    processed = generate(
                        engine,
                        settings,
                        config,
                        chat_model,
                        run_id,
                        log,
                        counts,
                        retry_rejected=retry_rejected,
                    )
                except Exception as error:
                    if isinstance(error, extraction_llm.ModelUnavailable):
                        event = "ilaas unavailable"
                    elif isinstance(error, SQLAlchemyError):
                        event = "database error"
                    else:
                        event = "extract generate failed"
                    log.error(
                        event,
                        error_class=type(error).__name__,
                        message=_message(error),
                        counts=counts.as_dict(),
                    )
                    row.finish("failed", {}, error, counts=counts.as_dict())
                    raise typer.Exit(EXIT_FAILED) from None
                row.finish("succeeded", {}, counts=counts.as_dict())
                log.info(
                    "extract generate succeeded",
                    projects_processed=processed,
                    counts=counts.as_dict(),
                )
            finally:
                _unlock(lock, EXTRACT_LOCK_KEY, log)
        finally:
            lock.close()
    finally:
        engine.dispose()
