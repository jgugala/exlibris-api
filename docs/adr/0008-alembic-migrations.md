# 0008: Alembic migrations own the schema

- Status: accepted
- Date: 2026-12-02

## Context

Until now the app created tables with `create_all` at startup (ADR 0001, ADR 0003). `create_all` only creates missing tables: it cannot add, drop or alter columns, or move data. The per-user shelf (#27) removes columns from `books`, so the schema needs versioned migrations before that change. SQLite supports little of `ALTER TABLE`, and Alembic can only drop a constraint it can name.

## Decision

Alembic owns the schema, in `migrations/`, starting from a baseline revision of `books` and `users`. `migrations/env.py` reads the URL from `DatabaseSettings` (`DATABASE_URL` or `.env`), a subset of `Settings` without auth secrets, and uses `render_as_batch=True`, so SQLite changes are done by copying the table. `Base.metadata` has a naming convention, so every constraint and index has a stable name. Migrations run as an explicit step (`uv run alembic upgrade head`), not in the lifespan: with several instances (stage 7), each would try to migrate on startup, and a failed migration would stop the app instead of the deploy. Tests create tables from the models with `create_all` for speed; `tests/test_migrations.py` upgrades an empty database to `head` and fails if autogenerate finds a difference from the models or the stored DDL differs from what `create_all` produces (autogenerate ignores table options such as `sqlite_autoincrement`).

## Consequences

Every model change comes with a migration (`uv run alembic revision --autogenerate -m "..."`), read and corrected by hand before it is committed: autogenerate sees a rename as a drop plus an add and does not always detect server defaults or some constraint types. Migrations render app-specific types such as `UTCDateTime` as plain SQLAlchemy types, so old revisions do not depend on today's models. A fresh setup or deploy must run `alembic upgrade head` before starting the app; otherwise requests fail with "no such table". Databases created earlier by `create_all` are recreated: there was no shared data worth migrating, and recreating avoids checking by hand that their schema matches the baseline before `alembic stamp`.
