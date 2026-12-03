import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Column, Engine, Integer, MetaData, inspect, text

from exlibris.database import create_db_engine
from exlibris.models import Base

ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"


@pytest.fixture
def alembic_config() -> Config:
    # env.py reads DATABASE_URL, which the autouse fixture points at a temporary file.
    config = Config(ALEMBIC_INI)
    # Leave logging alone: alembic.ini's logging setup would replace pytest's handlers.
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    engine = create_db_engine(database_url)
    yield engine
    engine.dispose()


def schema_diff(engine: Engine, metadata: MetaData) -> list[Any]:
    """What `alembic revision --autogenerate` would put in a new migration."""
    with engine.connect() as connection:
        return compare_metadata(MigrationContext.configure(connection), metadata)


def sqlite_ddl(engine: Engine) -> dict[str, str]:
    """The CREATE statements SQLite stores, by object name, whitespace and quotes removed."""
    query = text(
        "SELECT name, sql FROM sqlite_master"
        " WHERE sql IS NOT NULL AND tbl_name != 'alembic_version'"
    )
    with engine.connect() as connection:
        rows = connection.execute(query).all()
    return {name: re.sub(r'[\s"]+', " ", sql).strip() for name, sql in rows}


def test_upgrade_head_creates_tables(alembic_config: Config, engine: Engine) -> None:
    command.upgrade(alembic_config, "head")

    assert set(inspect(engine).get_table_names()) == {
        "alembic_version",
        "books",
        "shelf_entries",
        "users",
    }


def test_upgrade_head_matches_models(alembic_config: Config, engine: Engine) -> None:
    command.upgrade(alembic_config, "head")

    # Fails when a model changed without a migration: run `alembic revision --autogenerate`.
    assert schema_diff(engine, Base.metadata) == []


def test_upgrade_head_ddl_matches_create_all(
    alembic_config: Config, engine: Engine, tmp_path: Path
) -> None:
    # compare_metadata ignores table options such as sqlite_autoincrement on users, which
    # a batch migration silently drops when it rebuilds the table. Comparing the stored
    # DDL with what the tests run against (create_all) catches that too.
    reference = create_db_engine(f"sqlite:///{tmp_path / 'reference.db'}")
    Base.metadata.create_all(reference)

    command.upgrade(alembic_config, "head")

    assert sqlite_ddl(engine) == sqlite_ddl(reference)
    reference.dispose()


def test_schema_diff_detects_model_change_without_migration(
    alembic_config: Config, engine: Engine
) -> None:
    command.upgrade(alembic_config, "head")
    changed = MetaData(naming_convention=Base.metadata.naming_convention)
    for table in Base.metadata.tables.values():
        table.to_metadata(changed)
    changed.tables["books"].append_column(Column("language", Integer))

    diff = schema_diff(engine, changed)

    assert [(op[0], op[3].name) for op in diff] == [("add_column", "language")]


def test_downgrade_base_drops_tables(alembic_config: Config, engine: Engine) -> None:
    command.upgrade(alembic_config, "head")

    command.downgrade(alembic_config, "base")

    assert set(inspect(engine).get_table_names()) == {"alembic_version"}


def test_downgrade_one_step_restores_previous_ddl(
    alembic_config: Config, engine: Engine, database_url: str, tmp_path: Path
) -> None:
    # Each downgrade must leave exactly the schema its target revision created, or the
    # next upgrade starts from a database that no migration describes.
    reference_url = f"sqlite:///{tmp_path / 'reference.db'}"
    command.upgrade(alembic_config, "head")
    previous = command_revision_before_head(alembic_config)
    command.downgrade(alembic_config, "-1")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", reference_url)
        command.upgrade(alembic_config, previous)
    reference = create_db_engine(reference_url)

    assert sqlite_ddl(engine) == sqlite_ddl(reference)
    reference.dispose()


def command_revision_before_head(config: Config) -> str:
    head = ScriptDirectory.from_config(config).get_current_head()
    revision = ScriptDirectory.from_config(config).get_revision(head)
    assert revision is not None and isinstance(revision.down_revision, str)
    return revision.down_revision


def test_upgrade_head_without_jwt_secret_succeeds(
    alembic_config: Config,
    engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("JWT_SECRET")
    monkeypatch.chdir(tmp_path)  # no .env here that could supply the secret

    command.upgrade(alembic_config, "head")

    assert "users" in inspect(engine).get_table_names()
