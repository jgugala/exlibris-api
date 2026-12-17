from typing import Any

import pytest
from fastapi.testclient import TestClient

Headers = dict[str, str]


def book_data(**overrides: Any) -> dict[str, Any]:
    return {
        "isbn": "9780306406157",
        "title": "Effective Java",
        "author": "Joshua Bloch",
    } | overrides


# POST /books


def test_create_book_returns_201_with_id_and_sent_fields(client: TestClient, ann: Headers) -> None:
    payload = book_data(pages=412)

    response = client.post("/books", headers=ann, json=payload)

    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], int)
    assert body.items() >= payload.items()
    assert "created_at" in body


def test_create_book_minimal_applies_defaults(client: TestClient, ann: Headers) -> None:
    response = client.post("/books", headers=ann, json=book_data())

    assert response.json()["pages"] is None


def test_create_book_is_persisted(client: TestClient, ann: Headers) -> None:
    book_id = client.post("/books", headers=ann, json=book_data()).json()["id"]

    response = client.get(f"/books/{book_id}")

    assert response.status_code == 200
    assert response.json()["isbn"] == "9780306406157"


def test_create_book_duplicate_isbn_returns_409(client: TestClient, ann: Headers) -> None:
    client.post("/books", headers=ann, json=book_data())

    response = client.post("/books", headers=ann, json=book_data(title="Another title"))

    assert response.status_code == 409
    assert response.json() == {"detail": "Book with ISBN 9780306406157 already exists"}


def test_create_book_after_duplicate_still_works(client: TestClient, ann: Headers) -> None:
    client.post("/books", headers=ann, json=book_data())
    client.post("/books", headers=ann, json=book_data())

    response = client.post("/books", headers=ann, json=book_data(isbn="0306406152"))

    assert response.status_code == 201
    assert len(client.get("/books").json()) == 2


@pytest.mark.parametrize(
    "overrides",
    [
        {"pages": 0},
        {"isbn": "123"},
        {"title": ""},
        {"id": 1},
        # Reading data moved to the shelf (#27); the catalog no longer accepts it.
        {"status": "read"},
        {"rating": 5},
        {"review": "Great."},
    ],
)
def test_create_book_invalid_body_returns_422(
    client: TestClient, ann: Headers, overrides: dict[str, Any]
) -> None:
    response = client.post("/books", headers=ann, json=book_data(**overrides))

    assert response.status_code == 422


def test_create_book_without_token_returns_401(client: TestClient) -> None:
    response = client.post("/books", json=book_data())

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert client.get("/books").json() == []


def test_create_book_missing_body_returns_422(client: TestClient, ann: Headers) -> None:
    response = client.post("/books", headers=ann)

    assert response.status_code == 422


# GET /books


def test_list_books_empty_returns_empty_list(client: TestClient) -> None:
    response = client.get("/books")

    assert response.status_code == 200
    assert response.json() == []


def test_list_books_ordered_by_id(client: TestClient, ann: Headers) -> None:
    # On SQLite the id is the rowid, so a table scan returns id order even without
    # ORDER BY; this test documents the contract, the order_by matters for PostgreSQL.
    first = client.post("/books", headers=ann, json=book_data(isbn="0306406152")).json()
    second = client.post("/books", headers=ann, json=book_data(isbn="9780306406157")).json()

    response = client.get("/books")

    assert response.status_code == 200
    assert [book["id"] for book in response.json()] == [first["id"], second["id"]]


def create_books(client: TestClient, ann: Headers, count: int) -> list[int]:
    """Create ``count`` books with distinct 13-digit ISBNs and return their ids."""
    return [
        client.post("/books", headers=ann, json=book_data(isbn=f"{9780000000000 + n}")).json()["id"]
        for n in range(count)
    ]


def test_list_books_default_page_returns_first_20(client: TestClient, ann: Headers) -> None:
    ids = create_books(client, ann, 25)

    response = client.get("/books")

    assert response.status_code == 200
    assert [book["id"] for book in response.json()] == ids[:20]


def test_list_books_skip_and_limit_return_requested_page(client: TestClient, ann: Headers) -> None:
    ids = create_books(client, ann, 25)

    response = client.get("/books", params={"skip": 20, "limit": 10})

    assert response.status_code == 200
    assert [book["id"] for book in response.json()] == ids[20:]


def test_list_books_skip_past_end_returns_empty_list(client: TestClient, ann: Headers) -> None:
    create_books(client, ann, 3)

    response = client.get("/books", params={"skip": 10})

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"skip": -1}, {"skip": 2**63}, {"limit": "abc"}],
)
def test_list_books_invalid_pagination_returns_422(
    client: TestClient, params: dict[str, Any]
) -> None:
    response = client.get("/books", params=params)

    assert response.status_code == 422


# GET /books filters


def test_list_books_author_matches_case_insensitive_substring(
    client: TestClient, ann: Headers
) -> None:
    bloch = client.post("/books", headers=ann, json=book_data(isbn="9780000000001")).json()
    client.post("/books", headers=ann, json=book_data(isbn="9780000000002", author="Martin Fowler"))

    response = client.get("/books", params={"author": "bloch"})

    assert response.status_code == 200
    assert [b["id"] for b in response.json()] == [bloch["id"]]


def test_list_books_paginates_results_filtered_by_author(client: TestClient, ann: Headers) -> None:
    client.post("/books", headers=ann, json=book_data(isbn="9780000000001"))
    client.post("/books", headers=ann, json=book_data(isbn="9780000000002", author="Martin Fowler"))
    second = client.post("/books", headers=ann, json=book_data(isbn="9780000000003")).json()

    response = client.get("/books", params={"author": "bloch", "skip": 1, "limit": 1})

    assert response.status_code == 200
    assert [b["id"] for b in response.json()] == [second["id"]]


@pytest.mark.parametrize(
    "params",
    [
        {"author": ""},
        {"author": "   "},
        {"author": "x" * 256},
    ],
)
def test_list_books_invalid_filter_returns_422(client: TestClient, params: dict[str, Any]) -> None:
    response = client.get("/books", params=params)

    assert response.status_code == 422


def test_list_books_documents_only_author_filter_and_pagination(client: TestClient) -> None:
    parameters = client.get("/openapi.json").json()["paths"]["/books"]["get"]["parameters"]

    query_names = {p["name"] for p in parameters if p["in"] == "query"}

    # status and min_rating moved to the shelf with the reading data (#27).
    assert query_names == {"author", "skip", "limit"}


# GET /books/{book_id}


def test_get_book_returns_book(client: TestClient, ann: Headers) -> None:
    created = client.post("/books", headers=ann, json=book_data()).json()

    response = client.get(f"/books/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_get_book_missing_returns_404(client: TestClient) -> None:
    response = client.get("/books/999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found"}


def test_get_book_non_integer_id_returns_422(client: TestClient) -> None:
    response = client.get("/books/abc")

    assert response.status_code == 422


@pytest.mark.parametrize("book_id", [0, -(2**63) - 1, 2**63])
def test_get_book_id_out_of_range_returns_422(client: TestClient, book_id: int) -> None:
    response = client.get(f"/books/{book_id}")

    assert response.status_code == 422


# PATCH and DELETE moved to /admin/books (#29)


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_modify_book_on_catalog_path_returns_405(
    client: TestClient, ann: Headers, method: str
) -> None:
    book_id = client.post("/books", headers=ann, json=book_data()).json()["id"]

    response = client.request(method, f"/books/{book_id}", headers=ann, json={"pages": 4})

    assert response.status_code == 405
