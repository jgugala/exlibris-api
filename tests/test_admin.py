from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from exlibris.main import app
from exlibris.models import ShelfEntry

Headers = dict[str, str]


def book_data(**overrides: Any) -> dict[str, Any]:
    return {
        "isbn": "9780306406157",
        "title": "Effective Java",
        "author": "Joshua Bloch",
    } | overrides


# Every operation under /admin, read from the OpenAPI schema (included routers are not
# listed one route at a time in app.routes), so a route added later is covered too.
ADMIN_ROUTES = sorted(
    (method.upper(), path)
    for path, operations in app.openapi()["paths"].items()
    if path.startswith("/admin")
    for method in operations
)


def test_admin_router_covers_expected_routes() -> None:
    assert ADMIN_ROUTES == [
        ("DELETE", "/admin/books/{book_id}"),
        ("GET", "/admin/users"),
        ("PATCH", "/admin/books/{book_id}"),
    ]


# Access control: one router-level dependency guards every route


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
def test_admin_route_without_token_returns_401(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path.format(book_id=1), json={})

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
def test_admin_route_non_admin_returns_403(
    client: TestClient, ann: Headers, method: str, path: str
) -> None:
    response = client.request(method, path.format(book_id=1), headers=ann, json={})

    assert response.status_code == 403
    assert response.json() == {"detail": "Admin privileges required"}


def test_admin_route_non_admin_cannot_modify_book(
    client: TestClient, ann: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    book = create_book()

    client.patch(f"/admin/books/{book['id']}", headers=ann, json={"title": "Junk"})
    client.delete(f"/admin/books/{book['id']}", headers=ann)

    assert client.get(f"/books/{book['id']}").json() == book


def test_admin_routes_are_documented_with_bearer_auth(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    operation = paths["/admin/users"]["get"]

    assert operation["security"] == [{"OAuth2PasswordBearer": []}]
    assert operation["tags"] == ["admin"]


# GET /admin/users


def test_list_users_returns_users_without_password_hash(
    client: TestClient, ann: Headers, admin: Headers
) -> None:
    response = client.get("/admin/users", headers=admin)

    assert response.status_code == 200
    users = response.json()
    assert [(u["email"], u["is_admin"]) for u in users] == [
        ("ann@example.com", False),
        ("admin@example.com", True),
    ]
    assert all(set(u) == {"id", "email", "is_admin", "created_at"} for u in users)


def test_list_users_skip_and_limit_return_requested_page(
    client: TestClient, auth: Callable[[str], Headers], admin: Headers
) -> None:
    for name in ("bob", "cid", "dan"):
        auth(f"{name}@example.com")

    response = client.get("/admin/users", params={"skip": 1, "limit": 2}, headers=admin)

    assert [u["email"] for u in response.json()] == ["bob@example.com", "cid@example.com"]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"skip": -1}])
def test_list_users_invalid_pagination_returns_422(
    client: TestClient, admin: Headers, params: dict[str, Any]
) -> None:
    response = client.get("/admin/users", params=params, headers=admin)

    assert response.status_code == 422


# PATCH /admin/books/{book_id}


def test_update_book_changes_sent_field_and_keeps_others(
    client: TestClient, admin: Headers
) -> None:
    created = client.post("/books", headers=admin, json=book_data(pages=412)).json()

    response = client.patch(
        f"/admin/books/{created['id']}", headers=admin, json={"title": "New title"}
    )

    assert response.status_code == 200
    assert response.json() == created | {"title": "New title"}


def test_update_book_is_persisted(client: TestClient, admin: Headers) -> None:
    book_id = client.post("/books", headers=admin, json=book_data()).json()["id"]
    patched = client.patch(
        f"/admin/books/{book_id}", headers=admin, json={"author": "J. Bloch", "title": "New title"}
    )
    assert patched.status_code == 200

    response = client.get(f"/books/{book_id}")

    body = response.json()
    assert (body["author"], body["title"]) == ("J. Bloch", "New title")


def test_update_book_null_clears_pages(client: TestClient, admin: Headers) -> None:
    book_id = client.post("/books", headers=admin, json=book_data(pages=412)).json()["id"]

    response = client.patch(f"/admin/books/{book_id}", headers=admin, json={"pages": None})

    assert response.status_code == 200
    assert response.json()["pages"] is None
    assert client.get(f"/books/{book_id}").json()["pages"] is None


def test_update_book_empty_body_leaves_book_unchanged(client: TestClient, admin: Headers) -> None:
    created = client.post("/books", headers=admin, json=book_data(pages=3)).json()

    response = client.patch(f"/admin/books/{created['id']}", headers=admin, json={})

    assert response.status_code == 200
    assert response.json() == created


@pytest.mark.parametrize(
    "payload",
    [
        {"title": None},
        {"title": "   "},
        {"author": None},
        {"pages": 0},
        {"isbn": "0306406152"},
        {"status": "read"},
        {"rating": 4},
    ],
)
def test_update_book_invalid_body_returns_422(
    client: TestClient, admin: Headers, payload: dict[str, Any]
) -> None:
    created = client.post("/books", headers=admin, json=book_data()).json()

    response = client.patch(f"/admin/books/{created['id']}", headers=admin, json=payload)

    assert response.status_code == 422
    assert client.get(f"/books/{created['id']}").json() == created


def test_update_book_strips_whitespace(client: TestClient, admin: Headers) -> None:
    book_id = client.post("/books", headers=admin, json=book_data()).json()["id"]

    response = client.patch(
        f"/admin/books/{book_id}", headers=admin, json={"title": "  New title  "}
    )

    assert response.json()["title"] == "New title"


def test_update_book_missing_returns_404(client: TestClient, admin: Headers) -> None:
    response = client.patch("/admin/books/999", headers=admin, json={"pages": 4})

    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found"}


@pytest.mark.parametrize("book_id", [0, -(2**63) - 1, 2**63])
def test_update_book_id_out_of_range_returns_422(
    client: TestClient, admin: Headers, book_id: int
) -> None:
    response = client.patch(f"/admin/books/{book_id}", headers=admin, json={"pages": 4})

    assert response.status_code == 422


# DELETE /admin/books/{book_id}


def test_delete_book_returns_204_without_body(client: TestClient, admin: Headers) -> None:
    book_id = client.post("/books", headers=admin, json=book_data()).json()["id"]

    response = client.delete(f"/admin/books/{book_id}", headers=admin)

    assert response.status_code == 204
    assert response.content == b""


def test_delete_book_then_get_returns_404(client: TestClient, admin: Headers) -> None:
    book_id = client.post("/books", headers=admin, json=book_data()).json()["id"]
    client.delete(f"/admin/books/{book_id}", headers=admin)

    response = client.get(f"/books/{book_id}")

    assert response.status_code == 404


def test_delete_book_frees_isbn_for_new_book(client: TestClient, admin: Headers) -> None:
    book_id = client.post("/books", headers=admin, json=book_data()).json()["id"]
    client.delete(f"/admin/books/{book_id}", headers=admin)

    response = client.post("/books", headers=admin, json=book_data())

    assert response.status_code == 201


def test_delete_book_missing_returns_404(client: TestClient, admin: Headers) -> None:
    response = client.delete("/admin/books/999", headers=admin)

    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found"}


@pytest.mark.parametrize("book_id", [0, -(2**63) - 1, 2**63])
def test_delete_book_id_out_of_range_returns_422(
    client: TestClient, admin: Headers, book_id: int
) -> None:
    response = client.delete(f"/admin/books/{book_id}", headers=admin)

    assert response.status_code == 422


def test_delete_book_removes_its_shelf_entries(
    client: TestClient,
    ann: Headers,
    bob: Headers,
    admin: Headers,
    create_book: Callable[..., dict[str, Any]],
    db_session: Session,
) -> None:
    book_id = create_book()["id"]
    other_id = create_book()["id"]
    for headers in (ann, bob):
        client.post("/me/shelf", json={"book_id": book_id}, headers=headers)
    client.post("/me/shelf", json={"book_id": other_id}, headers=ann)

    response = client.delete(f"/admin/books/{book_id}", headers=admin)

    assert response.status_code == 204
    assert [e["book"]["id"] for e in client.get("/me/shelf", headers=ann).json()] == [other_id]
    assert client.get("/me/shelf", headers=bob).json() == []
    count = select(func.count()).select_from(ShelfEntry).where(ShelfEntry.book_id == book_id)
    assert db_session.scalar(count) == 0
