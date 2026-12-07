from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, event
from sqlalchemy.orm import Session

from exlibris.models import Book
from exlibris.schemas import ShelfEntryCreate
from exlibris.services import shelf as shelf_service
from exlibris.services.exceptions import (
    BookNotFoundError,
    DuplicateShelfEntryError,
    ShelfEntryNotFoundError,
)

Headers = dict[str, str]


@pytest.fixture
def auth(register_user: Callable[..., Any], login: Callable[..., str]) -> Callable[[str], Headers]:
    """Register a user and return Authorization headers for them."""

    def headers_for(email: str) -> Headers:
        register_user(email=email)
        return {"Authorization": f"Bearer {login(email=email)}"}

    return headers_for


@pytest.fixture
def ann(auth: Callable[[str], Headers]) -> Headers:
    return auth("ann@example.com")


@pytest.fixture
def bob(auth: Callable[[str], Headers]) -> Headers:
    return auth("bob@example.com")


@pytest.fixture
def create_book(client: TestClient) -> Callable[..., dict[str, Any]]:
    counter = iter(range(9780000000000, 9790000000000))

    def create(**overrides: Any) -> dict[str, Any]:
        data = {"isbn": str(next(counter)), "title": "Effective Java", "author": "Joshua Bloch"}
        response = client.post("/books", json=data | overrides)
        assert response.status_code == 201
        return response.json()

    return create


def shelve(client: TestClient, headers: Headers, book_id: int, **fields: Any) -> dict[str, Any]:
    response = client.post("/me/shelf", json={"book_id": book_id} | fields, headers=headers)
    assert response.status_code == 201
    return response.json()


# POST /me/shelf


def test_add_to_shelf_returns_201_with_defaults_and_nested_book(
    client: TestClient, ann: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    book = create_book()

    response = client.post("/me/shelf", json={"book_id": book["id"]}, headers=ann)

    assert response.status_code == 201
    body = response.json()
    assert body.pop("created_at")
    assert body == {"status": "want_to_read", "rating": None, "review": None, "book": book}


def test_add_to_shelf_stores_sent_reading_data(
    client: TestClient, ann: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    book_id = create_book()["id"]
    fields = {"status": "read", "rating": 5, "review": "Great."}

    response = client.post("/me/shelf", json={"book_id": book_id} | fields, headers=ann)

    assert response.status_code == 201
    assert response.json().items() >= fields.items()


def test_add_to_shelf_is_persisted(
    client: TestClient, ann: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    book_id = create_book()["id"]
    created = shelve(client, ann, book_id, rating=4)

    response = client.get(f"/me/shelf/{book_id}", headers=ann)

    assert response.status_code == 200
    assert response.json() == created


def test_add_to_shelf_same_book_twice_returns_409(
    client: TestClient, ann: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    book_id = create_book()["id"]
    first = shelve(client, ann, book_id, rating=4)

    response = client.post("/me/shelf", json={"book_id": book_id, "rating": 1}, headers=ann)

    assert response.status_code == 409
    assert response.json() == {"detail": "Book already on shelf"}
    assert client.get(f"/me/shelf/{book_id}", headers=ann).json() == first


def test_add_to_shelf_book_on_another_users_shelf_returns_201(
    client: TestClient, ann: Headers, bob: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    book_id = create_book()["id"]
    shelve(client, bob, book_id)

    response = client.post("/me/shelf", json={"book_id": book_id}, headers=ann)

    assert response.status_code == 201


def test_add_to_shelf_missing_book_returns_404(client: TestClient, ann: Headers) -> None:
    response = client.post("/me/shelf", json={"book_id": 999}, headers=ann)

    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found"}


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"book_id": 0},
        {"book_id": 2**63},
        {"book_id": "1"},
        {"book_id": 1, "rating": 6},
        {"book_id": 1, "status": "finished"},
        {"book_id": 1, "review": "  "},
        {"book_id": 1, "user_id": 2},
    ],
)
def test_add_to_shelf_invalid_body_returns_422(
    client: TestClient,
    ann: Headers,
    create_book: Callable[..., dict[str, Any]],
    payload: dict[str, Any],
) -> None:
    create_book()  # book 1 exists, so only the body can be at fault

    response = client.post("/me/shelf", json=payload, headers=ann)

    assert response.status_code == 422


# GET /me/shelf


def test_list_shelf_empty_returns_empty_list(client: TestClient, ann: Headers) -> None:
    response = client.get("/me/shelf", headers=ann)

    assert response.status_code == 200
    assert response.json() == []


def test_list_shelf_returns_only_callers_entries(
    client: TestClient, ann: Headers, bob: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    shared, anns, bobs = create_book()["id"], create_book()["id"], create_book()["id"]
    shelve(client, ann, shared, rating=5)
    shelve(client, ann, anns)
    shelve(client, bob, shared, rating=1)
    shelve(client, bob, bobs)

    response = client.get("/me/shelf", headers=ann)

    assert response.status_code == 200
    entries = response.json()
    assert [(e["book"]["id"], e["rating"]) for e in entries] == [(shared, 5), (anns, None)]


def test_list_shelf_ordered_by_time_added_not_book_id(
    client: TestClient, ann: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    older_book, newer_book = create_book()["id"], create_book()["id"]
    shelve(client, ann, newer_book)
    shelve(client, ann, older_book)

    response = client.get("/me/shelf", headers=ann)

    assert [e["book"]["id"] for e in response.json()] == [newer_book, older_book]


def test_list_shelf_skip_and_limit_return_requested_page(
    client: TestClient, ann: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    ids = [create_book()["id"] for _ in range(25)]
    for book_id in ids:
        shelve(client, ann, book_id)

    first_page = client.get("/me/shelf", headers=ann)
    last_page = client.get("/me/shelf", params={"skip": 20, "limit": 10}, headers=ann)

    assert [e["book"]["id"] for e in first_page.json()] == ids[:20]
    assert [e["book"]["id"] for e in last_page.json()] == ids[20:]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"skip": -1}, {"skip": 2**63}])
def test_list_shelf_invalid_pagination_returns_422(
    client: TestClient, ann: Headers, params: dict[str, Any]
) -> None:
    response = client.get("/me/shelf", params=params, headers=ann)

    assert response.status_code == 422


# GET /me/shelf/{book_id}


def test_get_shelf_entry_returns_entry_with_book(
    client: TestClient, ann: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    book = create_book()
    created = shelve(client, ann, book["id"], status="reading")

    response = client.get(f"/me/shelf/{book['id']}", headers=ann)

    assert response.status_code == 200
    assert response.json() == created
    assert response.json()["book"] == book


def test_get_shelf_entry_on_another_users_shelf_returns_404(
    client: TestClient, ann: Headers, bob: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    book_id = create_book()["id"]
    shelve(client, bob, book_id)

    response = client.get(f"/me/shelf/{book_id}", headers=ann)

    assert response.status_code == 404
    assert response.json() == {"detail": "Shelf entry not found"}


def test_get_shelf_entry_book_not_on_shelf_returns_404(
    client: TestClient, ann: Headers, create_book: Callable[..., dict[str, Any]]
) -> None:
    book_id = create_book()["id"]

    response = client.get(f"/me/shelf/{book_id}", headers=ann)

    assert response.status_code == 404


@pytest.mark.parametrize("book_id", [0, 2**63, "abc"])
def test_get_shelf_entry_invalid_book_id_returns_422(
    client: TestClient, ann: Headers, book_id: Any
) -> None:
    response = client.get(f"/me/shelf/{book_id}", headers=ann)

    assert response.status_code == 422


# Authentication


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/me/shelf", {"book_id": 1}),
        ("GET", "/me/shelf", None),
        ("GET", "/me/shelf/1", None),
    ],
)
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-jwt"}])
def test_shelf_without_valid_token_returns_401(
    client: TestClient,
    create_book: Callable[..., dict[str, Any]],
    method: str,
    path: str,
    body: dict[str, Any] | None,
    headers: Headers,
) -> None:
    create_book()

    response = client.request(method, path, json=body, headers=headers)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


# Service


@pytest.fixture
def user_id(db_session: Session, register_user: Callable[..., Any]) -> int:
    return register_user()["id"]


def add_book(session: Session, isbn: str = "9780306406157") -> int:
    book = Book(isbn=isbn, title="Effective Java", author="Joshua Bloch")
    session.add(book)
    session.commit()
    return book.id


@pytest.fixture
def count_queries(db_session: Session) -> Iterator[list[str]]:
    statements: list[str] = []

    def record(*args: Any) -> None:
        statements.append(args[2])

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    yield statements
    event.remove(engine, "before_cursor_execute", record)


def test_list_shelf_loads_books_in_the_same_query(
    db_session: Session, user_id: int, count_queries: list[str]
) -> None:
    for n in range(3):
        book_id = add_book(db_session, isbn=f"978000000000{n}")
        shelf_service.add_to_shelf(db_session, user_id, ShelfEntryCreate(book_id=book_id))
    db_session.expunge_all()
    count_queries.clear()

    entries = shelf_service.list_shelf(db_session, user_id)
    titles = [entry.book.title for entry in entries]

    assert titles == ["Effective Java"] * 3
    assert len(count_queries) == 1


def test_add_to_shelf_duplicate_raises_and_session_stays_usable(
    db_session: Session, user_id: int
) -> None:
    first, second = add_book(db_session), add_book(db_session, isbn="0306406152")
    shelf_service.add_to_shelf(db_session, user_id, ShelfEntryCreate(book_id=first))

    with pytest.raises(DuplicateShelfEntryError):
        shelf_service.add_to_shelf(db_session, user_id, ShelfEntryCreate(book_id=first))
    shelf_service.add_to_shelf(db_session, user_id, ShelfEntryCreate(book_id=second))

    assert len(shelf_service.list_shelf(db_session, user_id)) == 2


def test_add_to_shelf_book_deleted_after_check_raises_book_not_found(
    db_session: Session, user_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Simulates a concurrent delete between the existence check and the INSERT: the
    # first lookup still sees the book, so only the foreign key rejects the row.
    book_id = add_book(db_session)
    real_get = db_session.get
    lookups = iter([object()])
    monkeypatch.setattr(
        db_session, "get", lambda *a, **kw: next(lookups, None) or real_get(*a, **kw)
    )
    db_session.execute(delete(Book))
    db_session.commit()

    with pytest.raises(BookNotFoundError):
        shelf_service.add_to_shelf(db_session, user_id, ShelfEntryCreate(book_id=book_id))


def test_get_shelf_entry_missing_raises(db_session: Session, user_id: int) -> None:
    with pytest.raises(ShelfEntryNotFoundError) as exc_info:
        shelf_service.get_shelf_entry(db_session, user_id, 999)

    assert exc_info.value.book_id == 999


def test_add_to_shelf_book_deleted_after_commit_raises_book_not_found(
    db_session: Session, user_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Simulates a concurrent delete between the commit and the re-read: the cascade
    # removes the new entry, which must surface as a missing book, not a server error.
    book_id = add_book(db_session)
    real_get_entry = shelf_service.get_shelf_entry

    def delete_book_then_get(session: Session, uid: int, bid: int) -> Any:
        session.execute(delete(Book))
        session.commit()
        return real_get_entry(session, uid, bid)

    monkeypatch.setattr(shelf_service, "get_shelf_entry", delete_book_then_get)

    with pytest.raises(BookNotFoundError):
        shelf_service.add_to_shelf(db_session, user_id, ShelfEntryCreate(book_id=book_id))
