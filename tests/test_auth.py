from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from exlibris.models import User
from exlibris.services import users as users_service
from exlibris.services.security import verify_password


def user_data(**overrides: Any) -> dict[str, Any]:
    return {"email": "ann@example.com", "password": "correct horse"} | overrides


# POST /auth/register


def test_register_returns_201_with_public_fields(client: TestClient) -> None:
    response = client.post("/auth/register", json=user_data())

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "email", "is_admin", "created_at"}
    assert isinstance(body["id"], int)
    assert body["email"] == "ann@example.com"
    assert body["is_admin"] is False


def test_register_stores_email_lowercase(client: TestClient) -> None:
    response = client.post("/auth/register", json=user_data(email="Ann@Example.COM"))

    assert response.json()["email"] == "ann@example.com"


def test_register_duplicate_email_different_case_returns_409(client: TestClient) -> None:
    client.post("/auth/register", json=user_data(email="Ann@Example.com"))

    response = client.post("/auth/register", json=user_data(email="ann@example.com"))

    assert response.status_code == 409
    assert response.json() == {"detail": "Email already registered"}


def test_register_after_duplicate_still_works(client: TestClient) -> None:
    client.post("/auth/register", json=user_data())
    client.post("/auth/register", json=user_data())

    response = client.post("/auth/register", json=user_data(email="bob@example.com"))

    assert response.status_code == 201


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"password": "x" * 7}, id="password-too-short"),
        pytest.param({"password": "x" * 129}, id="password-too-long"),
        pytest.param({"email": "not-an-email"}, id="invalid-email"),
        pytest.param({"is_admin": True}, id="extra-field-is-admin"),
    ],
)
def test_register_invalid_body_returns_422(client: TestClient, overrides: dict[str, Any]) -> None:
    response = client.post("/auth/register", json=user_data(**overrides))

    assert response.status_code == 422


@pytest.mark.parametrize("length", [8, 128])
def test_register_password_length_bounds_accepted(client: TestClient, length: int) -> None:
    response = client.post("/auth/register", json=user_data(password="x" * length))

    assert response.status_code == 201


def test_register_stores_verifiable_hash_not_plain_password(
    client: TestClient, db_session: Session
) -> None:
    client.post("/auth/register", json=user_data())

    user = db_session.scalars(select(User)).one()

    assert user.password_hash != "correct horse"
    assert verify_password("correct horse", user.password_hash)


# POST /auth/token


def test_login_returns_bearer_token(client: TestClient, register_user: Callable[..., Any]) -> None:
    register_user()

    response = client.post(
        "/auth/token", data={"username": "ann@example.com", "password": "correct horse"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str)


def test_login_token_identifies_user_and_expires(
    client: TestClient, register_user: Callable[..., Any], jwt_secret: str
) -> None:
    user = register_user()

    response = client.post(
        "/auth/token", data={"username": "ann@example.com", "password": "correct horse"}
    )

    claims = jwt.decode(response.json()["access_token"], jwt_secret, algorithms=["HS256"])
    assert claims["sub"] == str(user["id"])
    lifetime = claims["exp"] - datetime.now(UTC).timestamp()
    assert 29 * 60 < lifetime <= 30 * 60


def test_login_email_is_case_insensitive(
    client: TestClient, register_user: Callable[..., Any]
) -> None:
    register_user()

    response = client.post(
        "/auth/token", data={"username": "Ann@Example.COM", "password": "correct horse"}
    )

    assert response.status_code == 200


@pytest.mark.parametrize(
    ("username", "password"),
    [
        pytest.param("ann@example.com", "wrong password", id="wrong-password"),
        pytest.param("bob@example.com", "correct horse", id="unknown-email"),
        pytest.param("not-an-email", "correct horse", id="invalid-email"),
        pytest.param("ann@example.com", "x" * 129, id="password-too-long"),
    ],
)
def test_login_bad_credentials_returns_401_with_one_message(
    client: TestClient, register_user: Callable[..., Any], username: str, password: str
) -> None:
    register_user()

    response = client.post("/auth/token", data={"username": username, "password": password})

    assert response.status_code == 401
    assert response.json() == {"detail": "Incorrect email or password"}
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_login_unknown_email_still_verifies_a_hash(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(users_service, "verify_dummy_password", calls.append)

    client.post("/auth/token", data={"username": "bob@example.com", "password": "correct horse"})

    assert calls == ["correct horse"]


def test_login_json_body_returns_422(client: TestClient, register_user: Callable[..., Any]) -> None:
    register_user()

    response = client.post(
        "/auth/token", json={"username": "ann@example.com", "password": "correct horse"}
    )

    assert response.status_code == 422


def test_openapi_declares_password_flow_for_swagger_authorize(client: TestClient) -> None:
    schemes = client.get("/openapi.json").json()["components"]["securitySchemes"]

    assert schemes["OAuth2PasswordBearer"]["flows"]["password"]["tokenUrl"] == "auth/token"
