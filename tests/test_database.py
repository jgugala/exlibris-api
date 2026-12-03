from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from exlibris.config import Settings
from exlibris.database import create_db_engine
from exlibris.dependencies import get_session
from exlibris.main import app, lifespan
from exlibris.models import Base, Book, ReadingStatus, ShelfEntry, User


def make_book(isbn: str = "9780134685991") -> Book:
    return Book(isbn=isbn, title="Effective Java", author="Joshua Bloch")


def test_startup_does_not_create_tables() -> None:
    with TestClient(app) as test_client:
        engine = test_client.app.state.engine

        assert inspect(engine).get_table_names() == []


def test_startup_uses_database_url_from_env(client: TestClient, tmp_path: Path) -> None:
    engine = client.app.state.engine

    assert engine.url.database == str(tmp_path / "test.db")


def test_settings_in_tests_never_point_at_default_database(tmp_path: Path) -> None:
    assert Settings().database_url == f"sqlite:///{tmp_path / 'test.db'}"


def test_create_book_sets_defaults(db_session: Session) -> None:
    book = make_book()
    db_session.add(book)
    db_session.commit()

    assert book.id is not None
    assert book.created_at is not None
    assert book.pages is None


def test_create_book_duplicate_isbn_raises_integrity_error(db_session: Session) -> None:
    db_session.add(make_book())
    db_session.commit()
    db_session.add(make_book())

    with pytest.raises(IntegrityError):
        db_session.commit()


@pytest.mark.usefixtures("schema")
def test_get_session_yields_session_bound_to_app_database() -> None:
    # A throwaway app with the real lifespan, so no test route leaks into the main app.
    test_app = FastAPI(lifespan=lifespan)

    @test_app.post("/books-count")
    def count_after_insert(session: Annotated[Session, Depends(get_session)]) -> int:
        session.add(make_book())
        session.commit()
        return len(session.scalars(select(Book)).all())

    with TestClient(test_app) as test_client:
        response = test_client.post("/books-count")

    assert response.status_code == 200
    assert response.json() == 1


def test_created_at_is_utc_aware_after_reload(db_session: Session) -> None:
    book = make_book()
    db_session.add(book)
    db_session.commit()
    db_session.expire_all()

    reloaded = db_session.get(Book, book.id)

    assert reloaded is not None
    assert reloaded.created_at.tzinfo is UTC
    assert reloaded.created_at <= datetime.now(UTC)


def test_created_at_with_other_offset_is_stored_as_utc(db_session: Session) -> None:
    warsaw_noon = datetime(2026, 10, 28, 12, 0, tzinfo=timezone(timedelta(hours=1)))
    book = make_book()
    book.created_at = warsaw_noon
    db_session.add(book)
    db_session.commit()
    db_session.expire_all()

    reloaded = db_session.get(Book, book.id)

    assert reloaded is not None
    assert reloaded.created_at == datetime(2026, 10, 28, 11, 0, tzinfo=UTC)


def test_in_memory_database_is_shared_across_threads() -> None:
    engine = create_db_engine("sqlite://")
    Base.metadata.create_all(engine)

    def table_names() -> list[str]:
        return inspect(engine).get_table_names()

    with ThreadPoolExecutor(max_workers=1) as executor:
        names = executor.submit(table_names).result()

    engine.dispose()
    assert "books" in names


def add_shelf_entry(session: Session) -> ShelfEntry:
    entry = ShelfEntry(user=User(email="ann@example.com", password_hash="x"), book=make_book())
    session.add(entry)
    session.commit()
    return entry


def test_create_shelf_entry_sets_defaults(db_session: Session) -> None:
    entry = add_shelf_entry(db_session)

    assert entry.status is ReadingStatus.WANT_TO_READ
    assert (entry.rating, entry.review) == (None, None)
    assert entry.created_at is not None


def test_shelf_entry_duplicate_user_and_book_raises_integrity_error(db_session: Session) -> None:
    entry = add_shelf_entry(db_session)
    db_session.add(ShelfEntry(user_id=entry.user_id, book_id=entry.book_id))

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_shelf_entry_unknown_book_raises_integrity_error(db_session: Session) -> None:
    # Fails only because database.py turns on PRAGMA foreign_keys for SQLite.
    entry = add_shelf_entry(db_session)
    db_session.add(ShelfEntry(user_id=entry.user_id, book_id=999))

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_delete_book_cascades_to_shelf_entries(db_session: Session) -> None:
    book_id = add_shelf_entry(db_session).book_id
    db_session.execute(delete(Book).where(Book.id == book_id))
    db_session.commit()

    assert db_session.scalars(select(ShelfEntry)).all() == []


def test_delete_user_cascades_to_shelf_entries(db_session: Session) -> None:
    entry = add_shelf_entry(db_session)
    user_id, book_id = entry.user_id, entry.book_id
    db_session.execute(delete(User).where(User.id == user_id))
    db_session.commit()

    assert db_session.scalars(select(ShelfEntry)).all() == []
    assert db_session.scalars(select(Book)).one().id == book_id
