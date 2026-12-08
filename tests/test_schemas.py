import json
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from exlibris.models import Book, ReadingStatus
from exlibris.schemas import (
    BookCreate,
    BookRead,
    BookUpdate,
    ShelfEntryCreate,
    ShelfEntryUpdate,
    ShelfFilters,
)


def book_data(**overrides: Any) -> dict[str, Any]:
    return {
        "isbn": "9780306406157",
        "title": "Effective Java",
        "author": "Joshua Bloch",
    } | overrides


# BookCreate


def test_create_book_minimal_applies_defaults() -> None:
    book = BookCreate.model_validate(book_data())

    assert book.pages is None


@pytest.mark.parametrize("isbn", ["0306406152", "080442957X", "9780306406157"])
def test_create_book_valid_isbn_passes(isbn: str) -> None:
    assert BookCreate.model_validate(book_data(isbn=isbn)).isbn == isbn


@pytest.mark.parametrize(
    "isbn",
    [
        "12345678901",  # 11 characters
        "030640615",  # 9 characters
        "97803064061570",  # 14 characters
        "080442957x",  # lowercase x
        "978030640615X",  # X is only allowed in ISBN-10
        "X306406152",  # X only as the last character
        "978-0306406157",  # hyphens are not stripped
        "٩٧٨٠٣٠٦٤٠٦١٥٧",  # Arabic-Indic digits
        "９７８０３０６４０６１５７",  # fullwidth digits
    ],
)
def test_create_book_invalid_isbn_raises(isbn: str) -> None:
    with pytest.raises(ValidationError):
        BookCreate.model_validate(book_data(isbn=isbn))


@pytest.mark.parametrize("pages", [0, -1, 100_001, 2**63])
def test_create_book_pages_out_of_range_raises(pages: int) -> None:
    with pytest.raises(ValidationError):
        BookCreate.model_validate(book_data(pages=pages))


@pytest.mark.parametrize("value", [True, 3.0, "3"])
def test_create_book_non_integer_json_pages_raises(value: Any) -> None:
    payload = json.dumps(book_data(pages=value))

    with pytest.raises(ValidationError):
        BookCreate.model_validate_json(payload)


@pytest.mark.parametrize("field", ["title", "author"])
@pytest.mark.parametrize("value", ["", "   ", "x" * 256])
def test_create_book_invalid_title_or_author_raises(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        BookCreate.model_validate(book_data(**{field: value}))


def test_create_book_strips_title_whitespace() -> None:
    assert BookCreate.model_validate(book_data(title="  Dune  ")).title == "Dune"


@pytest.mark.parametrize("field", ["status", "rating", "review"])
def test_create_book_reading_field_raises(field: str) -> None:
    # Moved to the shelf (#27); extra="forbid" rejects it instead of ignoring it.
    with pytest.raises(ValidationError):
        BookCreate.model_validate(book_data(**{field: "read"}))


@pytest.mark.parametrize("field", ["isbn", "title", "author"])
def test_create_book_missing_required_field_raises(field: str) -> None:
    data = book_data()
    del data[field]

    with pytest.raises(ValidationError):
        BookCreate.model_validate(data)


def test_create_book_unknown_field_raises() -> None:
    with pytest.raises(ValidationError):
        BookCreate.model_validate(book_data(id=1))


# BookUpdate


def test_update_book_dump_exclude_unset_contains_only_sent_fields() -> None:
    update = BookUpdate.model_validate({"pages": 4})

    assert update.model_dump(exclude_unset=True) == {"pages": 4}


def test_update_book_isbn_raises() -> None:
    with pytest.raises(ValidationError):
        BookUpdate.model_validate({"isbn": "0306406152"})


def test_update_book_empty_payload_is_valid() -> None:
    assert BookUpdate.model_validate({}).model_dump(exclude_unset=True) == {}


def test_update_book_null_clears_pages() -> None:
    update = BookUpdate.model_validate({"pages": None})

    assert update.model_dump(exclude_unset=True) == {"pages": None}


@pytest.mark.parametrize("field", ["title", "author"])
def test_update_book_null_for_required_field_raises(field: str) -> None:
    with pytest.raises(ValidationError):
        BookUpdate.model_validate({field: None})


@pytest.mark.parametrize(
    "payload",
    [{"pages": 0}, {"title": "  "}, {"status": "read"}, {"rating": 4}],
)
def test_update_book_invalid_value_raises(payload: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        BookUpdate.model_validate(payload)


@pytest.mark.parametrize("field", ["title", "author"])
def test_update_book_json_schema_has_no_null_default(field: str) -> None:
    schema = BookUpdate.model_json_schema()

    assert "default" not in schema["properties"][field]


# BookRead


def test_read_book_from_orm_object_maps_all_fields() -> None:
    created_at = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
    book = Book(
        id=7,
        isbn="9780306406157",
        title="Effective Java",
        author="Joshua Bloch",
        pages=412,
        created_at=created_at,
    )

    read = BookRead.model_validate(book)

    assert read.model_dump() == {
        "id": 7,
        "isbn": "9780306406157",
        "title": "Effective Java",
        "author": "Joshua Bloch",
        "pages": 412,
        "created_at": created_at,
    }


# ShelfEntryCreate


def shelf_data(**overrides: Any) -> dict[str, Any]:
    return {"book_id": 1} | overrides


def test_create_shelf_entry_minimal_applies_defaults() -> None:
    entry = ShelfEntryCreate.model_validate(shelf_data())

    assert entry.status is ReadingStatus.WANT_TO_READ
    assert (entry.rating, entry.review) == (None, None)


@pytest.mark.parametrize("rating", [1, 5])
def test_create_shelf_entry_rating_bounds_pass(rating: int) -> None:
    assert ShelfEntryCreate.model_validate(shelf_data(rating=rating)).rating == rating


@pytest.mark.parametrize(
    "overrides",
    [
        {"rating": 0},
        {"rating": 6},
        {"status": "finished"},
        {"review": ""},
        {"review": "   "},
        {"review": "x" * 10_001},
        {"book_id": 0},
        {"book_id": 2**63},
        {"user_id": 2},
    ],
)
def test_create_shelf_entry_invalid_value_raises(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ShelfEntryCreate.model_validate(shelf_data(**overrides))


@pytest.mark.parametrize("field", ["book_id", "rating"])
@pytest.mark.parametrize("value", [True, 3.0, "3"])
def test_create_shelf_entry_non_integer_json_value_raises(field: str, value: Any) -> None:
    payload = json.dumps(shelf_data(**{field: value}))

    with pytest.raises(ValidationError):
        ShelfEntryCreate.model_validate_json(payload)


def test_create_shelf_entry_strips_review_whitespace() -> None:
    entry = ShelfEntryCreate.model_validate(shelf_data(review=" Great. "))

    assert entry.review == "Great."


def test_create_shelf_entry_missing_book_id_raises() -> None:
    with pytest.raises(ValidationError):
        ShelfEntryCreate.model_validate({})


# ShelfEntryUpdate


def test_update_shelf_entry_empty_payload_is_valid() -> None:
    assert ShelfEntryUpdate.model_validate({}).model_dump(exclude_unset=True) == {}


@pytest.mark.parametrize("field", ["rating", "review"])
def test_update_shelf_entry_null_clears_field(field: str) -> None:
    update = ShelfEntryUpdate.model_validate({field: None})

    assert update.model_dump(exclude_unset=True) == {field: None}


@pytest.mark.parametrize(
    "payload",
    [
        {"status": None},
        {"status": "finished"},
        {"rating": 0},
        {"rating": 6},
        {"rating": 4.0},
        {"rating": True},
        {"review": "  "},
        {"book_id": 1},
        {"user_id": 1},
    ],
)
def test_update_shelf_entry_invalid_payload_raises(payload: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ShelfEntryUpdate.model_validate_json(json.dumps(payload))


def test_update_shelf_entry_json_schema_has_no_null_default_for_status() -> None:
    schema = ShelfEntryUpdate.model_json_schema()

    assert "default" not in schema["properties"]["status"]


# ShelfFilters


@pytest.mark.parametrize(
    "kwargs", [{"min_rating": 0}, {"min_rating": 6}, {"status": "finished"}, {"author": " "}]
)
def test_shelf_filters_invalid_value_raises(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ShelfFilters(**kwargs)
