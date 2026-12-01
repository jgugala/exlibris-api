from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from exlibris.database import init_db
from exlibris.main import app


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
def client() -> Iterator[TestClient]:
    # The context manager runs the lifespan, which creates the engine and tables.
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session(database_url: str) -> Iterator[Session]:
    engine = init_db(database_url)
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
