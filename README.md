# Ex Libris API

[![CI](https://github.com/jgugala/exlibris-api/actions/workflows/ci.yml/badge.svg)](https://github.com/jgugala/exlibris-api/actions/workflows/ci.yml)

A FastAPI service for tracking the books you read: keep a personal shelf, mark reading status, rate books and write reviews. Book metadata is fetched automatically from [Open Library](https://openlibrary.org/developers/api).

The name comes from the bookplate that marks who a book belongs to: every book on a shelf here belongs to a specific user.

Work in progress. See the [roadmap](docs/roadmap.md) for the planned stages.

## Getting started

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pre-commit install
cp .env.example .env  # then set JWT_SECRET (the app does not start without it)
uv run alembic upgrade head  # create or update the database schema
uv run fastapi dev src/exlibris/main.py
```

Interactive API docs: http://127.0.0.1:8000/docs

### Admin accounts

Registration never creates admins. To make a registered user an admin (needed for `/admin` endpoints: listing users, editing and deleting catalog books), run on the server:

```bash
uv run exlibris grant-admin ann@example.com
```

See [ADR 0010](docs/adr/0010-admin-role-and-catalog-access.md) for who may change the catalog.

## Development

```bash
uv run ruff check --fix . && uv run ruff format .
uv run pytest
uv run pre-commit run --all-files  # all pre-commit hooks on the whole repo
```

## Database migrations

[Alembic](https://alembic.sqlalchemy.org/) owns the schema (see [ADR 0008](docs/adr/0008-alembic-migrations.md)); the app never creates tables. Migrations use the same `DATABASE_URL` as the app.

After changing a model:

```bash
uv run alembic revision --autogenerate -m "add shelf entries"  # writes migrations/versions/<date>-<rev>_<slug>.py
# read the generated file and fix it: renames show up as drop + add, data is not moved
uv run alembic upgrade head
uv run pytest tests/test_migrations.py  # migrations produce the same schema as the models
```

A database created before migrations existed (by `create_all`, before #33) makes `upgrade head` fail with "table books already exists". Delete the file and run `uv run alembic upgrade head` again.

Useful commands: `uv run alembic current`, `uv run alembic downgrade -1`, `uv run alembic upgrade head --sql` (print the SQL without running it).
