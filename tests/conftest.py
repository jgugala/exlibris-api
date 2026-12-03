from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from exlibris.database import create_db_engine
from exlibris.main import app
from exlibris.models import Base


@pytest.fixture(autouse=True)
def database_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Point every test at its own temporary SQLite file, never at exlibris.db."""
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    return url


TEST_JWT_SECRET = "test-secret-at-least-32-characters-long"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch: pytest.MonkeyPatch) -> str:
    """A fixed signing key, so tests can craft their own tokens."""
    monkeypatch.setenv("JWT_SECRET", TEST_JWT_SECRET)
    # Pinned too, so a developer's .env cannot change the lifetime tests expect.
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    return TEST_JWT_SECRET


@pytest.fixture
def schema(database_url: str) -> None:
    """Create the tables in the test database straight from the models.

    Faster than running the migrations for every test. test_migrations.py checks that
    the migrations produce the same schema.
    """
    engine = create_db_engine(database_url)
    Base.metadata.create_all(engine)
    engine.dispose()


@pytest.fixture
def client(schema: None) -> Iterator[TestClient]:
    # The context manager runs the lifespan, which creates the engine (not the tables).
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session(schema: None, database_url: str) -> Iterator[Session]:
    engine = create_db_engine(database_url)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def register_user(client: TestClient) -> Callable[..., dict[str, Any]]:
    def register(email: str = "ann@example.com", password: str = "correct horse") -> dict[str, Any]:
        response = client.post("/auth/register", json={"email": email, "password": password})
        assert response.status_code == 201
        return response.json()

    return register


@pytest.fixture
def login(client: TestClient) -> Callable[..., str]:
    def log_in(email: str = "ann@example.com", password: str = "correct horse") -> str:
        response = client.post("/auth/token", data={"username": email, "password": password})
        assert response.status_code == 200
        return response.json()["access_token"]

    return log_in
