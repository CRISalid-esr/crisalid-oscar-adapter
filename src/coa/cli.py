"""The `coa` command line (AD-5).

Exit codes: 0 success; 1 refresh failed (plugin error, invalid snapshot, delete guard,
write error);
2 configuration error (missing or invalid setting, unknown plugin).
"""

from typing import Any

import structlog
import typer
from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from coa.oscar import OscarSettings, oscar_session
from coa.plugins import TargetSnapshot, UnknownPluginError, load_plugin
from coa.sync import (
    DeleteGuardError,
    InvalidSnapshotError,
    RefreshCounts,
    SyncSettings,
    apply_plan,
    plan_refresh,
)
from coa.target.settings import TargetConnectionSettings

EXIT_FAILED = 1
EXIT_CONFIGURATION = 2

app = typer.Typer(name="coa", help="crisalid-oscar-adapter commands.", add_completion=False)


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


@app.command()
def refresh() -> None:
    """Read the institution's Oscar scope and write it to the target tables."""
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

    # No connection to the intermediate database exists before transform returns.
    try:
        plugin = factory()
        with oscar_session(oscar_settings) as session:
            snapshot = plugin.transform(session)
        if not isinstance(snapshot, TargetSnapshot):
            raise TypeError(f"transform returned {type(snapshot).__name__}, not TargetSnapshot")
    except Exception as error:
        log.error("transform failed", error_class=type(error).__name__, message=str(error))
        raise typer.Exit(EXIT_FAILED) from None

    applied: RefreshCounts = {}

    def on_progress(counts: RefreshCounts) -> None:
        applied.update(counts)
        log.info("transaction committed", applied=_counts(counts))

    engine: Engine | None = None
    try:
        engine = create_engine(target_settings.target_database_url, poolclass=NullPool)
        with engine.connect() as conn:
            plan = plan_refresh(
                snapshot, conn, sync_settings.source_system, sync_settings.max_delete_ratio
            )
        log.info("refresh planned", planned=_counts(plan.planned))
        counts = apply_plan(plan, engine, on_progress)
    except InvalidSnapshotError as error:
        log.error("invalid snapshot", error_class=type(error).__name__, message=str(error))
        raise typer.Exit(EXIT_FAILED) from None
    except DeleteGuardError as error:
        log.error(
            "delete guard",
            error_class=type(error).__name__,
            message=str(error),
            ratios=error.ratios,
            max_delete_ratio=sync_settings.max_delete_ratio,
        )
        raise typer.Exit(EXIT_FAILED) from None
    except SQLAlchemyError as error:
        log.error(
            "database error",
            error_class=type(error).__name__,
            message=str(getattr(error, "orig", None) or error),
            applied=_counts(applied),
        )
        raise typer.Exit(EXIT_FAILED) from None
    finally:
        if engine is not None:
            engine.dispose()

    log.info("refresh succeeded", applied=_counts(counts))
