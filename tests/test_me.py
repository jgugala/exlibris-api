from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from exlibris.models import User


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def make_token(secret: str, **claims: Any) -> str:
    defaults = {"sub": "1", "exp": datetime.now(UTC) + timedelta(minutes=5)}
    return jwt.encode(defaults | claims, secret, algorithm="HS256")


def test_read_me_returns_current_user(
    client: TestClient, register_user: Callable[..., Any], login: Callable[..., str]
) -> None:
    user = register_user()
    token = login()

    response = client.get("/me", headers=bearer(token))

    assert response.status_code == 200
    assert response.json() == user


def test_read_me_returns_the_token_owner_not_another_user(
    client: TestClient, register_user: Callable[..., Any], login: Callable[..., str]
) -> None:
    register_user()
    bob = register_user(email="bob@example.com")
    token = login(email="bob@example.com")

    response = client.get("/me", headers=bearer(token))

    assert response.json()["id"] == bob["id"]


def test_read_me_without_token_returns_401(client: TestClient) -> None:
    response = client.get("/me")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "token_factory",
    [
        pytest.param(lambda secret: "not-a-jwt", id="malformed"),
        pytest.param(
            lambda secret: make_token(secret, exp=datetime.now(UTC) - timedelta(seconds=1)),
            id="expired",
        ),
        pytest.param(
            lambda secret: make_token("another-secret-32-characters-long!!"), id="bad-signature"
        ),
        pytest.param(
            lambda secret: jwt.encode(
                {"exp": datetime.now(UTC) + timedelta(minutes=5)}, secret, algorithm="HS256"
            ),
            id="no-sub",
        ),
        pytest.param(
            lambda secret: jwt.encode({"sub": "1"}, secret, algorithm="HS256"), id="no-exp"
        ),
        pytest.param(lambda secret: make_token(secret, sub="ann"), id="non-numeric-sub"),
        pytest.param(lambda secret: make_token(secret, sub="+1"), id="signed-sub"),
        pytest.param(lambda secret: make_token(secret, sub="9" * 20), id="sub-out-of-range"),
        pytest.param(lambda secret: make_token(secret, sub=1), id="integer-sub"),
        pytest.param(
            lambda secret: jwt.encode(
                {"sub": "1", "exp": datetime.now(UTC) + timedelta(minutes=5)},
                None,
                algorithm="none",
            ),
            id="alg-none",
        ),
    ],
)
def test_read_me_invalid_token_returns_401(
    client: TestClient,
    register_user: Callable[..., Any],
    jwt_secret: str,
    token_factory: Callable[[str], str],
) -> None:
    register_user()

    response = client.get("/me", headers=bearer(token_factory(jwt_secret)))

    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials"}
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_read_me_deleted_user_returns_401(
    client: TestClient,
    register_user: Callable[..., Any],
    login: Callable[..., str],
    db_session: Session,
) -> None:
    register_user()
    token = login()
    db_session.execute(delete(User))
    db_session.commit()

    response = client.get("/me", headers=bearer(token))

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_read_me_deleted_user_token_does_not_match_next_registered_user(
    client: TestClient,
    register_user: Callable[..., Any],
    login: Callable[..., str],
    db_session: Session,
) -> None:
    register_user()
    token = login()
    db_session.execute(delete(User))
    db_session.commit()
    register_user(email="bob@example.com")

    response = client.get("/me", headers=bearer(token))

    assert response.status_code == 401
