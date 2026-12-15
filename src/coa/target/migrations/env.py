"""Alembic environment for the intermediate database (AD-17, AD-18).

The database URL and the CDB role come from `config.attributes["settings"]` when the
caller provides a `TargetSettings`, else from the environment through `TargetSettings()`.
All pending revisions run in one transaction, as the owner role of the URL.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool, text

from coa.target.settings import TargetSettings
from coa.target.tables import COA_INTERNAL, metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def _settings() -> TargetSettings:
    settings = config.attributes.get("settings")
    if settings is None:
        settings = TargetSettings()  # type: ignore[call-arg]  # filled from the environment
        config.attributes["settings"] = settings
    if not isinstance(settings, TargetSettings):
        raise TypeError("config.attributes['settings'] must be a TargetSettings")
    return settings


def run_migrations_online() -> None:
    settings = _settings()
    engine = create_engine(settings.target_database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=metadata,
            version_table_schema=COA_INTERNAL,
            include_schemas=True,
            transaction_per_migration=False,
        )
        with context.begin_transaction():
            # Alembic creates its version table before running 0001, so its schema
            # must exist first.
            connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {COA_INTERNAL}"))
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Offline (--sql) mode is not supported: migrations inspect the database")
run_migrations_online()
