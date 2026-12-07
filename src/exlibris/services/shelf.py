from collections.abc import Sequence

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from exlibris.models import Book, ShelfEntry
from exlibris.schemas import ShelfEntryCreate
from exlibris.services.exceptions import (
    BookNotFoundError,
    DuplicateShelfEntryError,
    ShelfEntryNotFoundError,
)


def _user_entries(user_id: int) -> Select[ShelfEntry]:
    """Entries of one user with their book loaded in the same query.

    joinedload rather than selectinload: each entry has exactly one book, so the JOIN
    adds no rows and pagination applies to entries as written. innerjoin is safe because
    book_id is NOT NULL. Without it, serializing the nested book would lazy-load it with
    one query per entry.
    """
    return (
        select(ShelfEntry)
        .where(ShelfEntry.user_id == user_id)
        .options(joinedload(ShelfEntry.book, innerjoin=True))
    )


def add_to_shelf(session: Session, user_id: int, data: ShelfEntryCreate) -> ShelfEntry:
    if session.get(Book, data.book_id) is None:
        raise BookNotFoundError(data.book_id)
    session.add(ShelfEntry(user_id=user_id, **data.model_dump()))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        # Either the UNIQUE (user_id, book_id) constraint, which also covers two
        # concurrent requests, or the book's foreign key if the book was deleted after
        # the check above. Look again to tell them apart.
        if session.get(Book, data.book_id) is None:
            raise BookNotFoundError(data.book_id) from None
        raise DuplicateShelfEntryError(data.book_id) from None
    try:
        # Re-read with the book joined in, rather than refresh() plus a lazy load.
        return get_shelf_entry(session, user_id, data.book_id)
    except ShelfEntryNotFoundError:
        # The book was deleted right after the commit, and the cascade took the entry.
        raise BookNotFoundError(data.book_id) from None


def list_shelf(
    session: Session, user_id: int, skip: int = 0, limit: int | None = None
) -> Sequence[ShelfEntry]:
    """The user's entries in the order they were added; ``limit=None`` means no limit."""
    query = _user_entries(user_id).order_by(ShelfEntry.id).offset(skip).limit(limit)
    return session.scalars(query).all()


def get_shelf_entry(session: Session, user_id: int, book_id: int) -> ShelfEntry:
    """The user's entry for a book. Another user's entry is reported as not found, so
    the response does not reveal what is on other shelves."""
    query = _user_entries(user_id).where(ShelfEntry.book_id == book_id)
    entry = session.scalars(query).one_or_none()
    if entry is None:
        raise ShelfEntryNotFoundError(book_id)
    return entry
