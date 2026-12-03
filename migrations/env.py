"""Alembic entry point: run by every alembic command to connect to the database.

The URL comes from DatabaseSettings (DATABASE_URL or .env), not from alembic.ini, so the
app and migrations always point at the same database, and migrations never need auth
secrets such as JWT_SECRET.
"""

from logging.config import fileConfig
from typing import Any

from alembic import context
from alembic.autogenerate.api import AutogenContext
from sqlalchemy import create_engine, pool

from exlibris.config import DatabaseSettings

# Importing the package registers every model on Base.metadata, which autogenerate
# compares against the database.
from exlibris.models import Base, UTCDateTime

config = context.config

# Callers that run migrations in-process (tests) set configure_logger to False, because
# fileConfig replaces the root logger's handlers.
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def render_item(type_: str, obj: Any, autogen_context: AutogenContext) -> str | bool:
    """Render app-specific column types as plain SQLAlchemy types.

    Migrations must not import application code: a migration written today has to run
    unchanged after the models it was generated from have moved on. UTCDateTime only
    converts values in Python; the column itself is DateTime(timezone=True).
    """
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def configure(**kwargs: Any) -> None:
    context.configure(
        target_metadata=target_metadata,
        # SQLite cannot ALTER most of a table; batch mode copies it into a new table.
        render_as_batch=True,
        render_item=render_item,
        **kwargs,
    )


def run_migrations_offline() -> None:
    """Emit the SQL to stdout instead of running it (alembic upgrade head --sql)."""
    configure(
        url=DatabaseSettings().database_url,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # NullPool: a short-lived command needs no connection pool. A plain create_engine,
    # not create_db_engine: foreign keys must stay off while migrating, because batch
    # mode drops and recreates a table, and with ON DELETE CASCADE enforced, dropping
    # books would delete every shelf entry that references it.
    engine = create_engine(DatabaseSettings().database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
