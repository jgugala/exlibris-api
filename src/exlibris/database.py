from typing import Any

from sqlalchemy import Engine, StaticPool, create_engine, event


def _enable_sqlite_foreign_keys(dbapi_connection: Any, connection_record: Any) -> None:
    # SQLite ignores FOREIGN KEY constraints, ON DELETE CASCADE included, unless this
    # pragma is set, and it is per connection, so it runs on every new one.
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_db_engine(url: str) -> Engine:
    """Create the engine. It does not create or alter tables: Alembic owns the schema."""
    kwargs: dict[str, Any] = {}
    if url.startswith("sqlite"):
        # SQLite connections are bound to their thread by default, but sync endpoints
        # run in a thread pool, so a session may be used outside the creating thread.
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in ("sqlite://", "sqlite:///:memory:"):
            # Each connection to :memory: is a separate database; share a single one.
            kwargs["poolclass"] = StaticPool
    engine = create_engine(url, **kwargs)
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine
