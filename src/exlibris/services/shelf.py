from collections.abc import Sequence

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, contains_eager
from sqlalchemy.orm.exc import StaleDataError

from exlibris.models import Book, ShelfEntry
from exlibris.schemas import ShelfEntryCreate, ShelfEntryUpdate, ShelfFilters
from exlibris.services.exceptions import (
    BookNotFoundError,
    DuplicateShelfEntryError,
    ShelfEntryNotFoundError,
)
from exlibris.services.query import contains_ignoring_case


def _user_entries(user_id: int) -> Select[ShelfEntry]:
    """Entries of one user with their book loaded in the same query.

    An explicit JOIN with contains_eager, rather than joinedload: the same join both
    loads the nested book and lets filters refer to Book columns (joinedload would add
    a second, aliased join that filters cannot use). Each entry has exactly one book
    (book_id is NOT NULL), so the inner join adds no rows and pagination applies to
    entries as written. Without it, serializing the nested book would lazy-load it with
    one query per entry.
    """
    return (
        select(ShelfEntry)
        .join(ShelfEntry.book)
        .where(ShelfEntry.user_id == user_id)
        .options(contains_eager(ShelfEntry.book))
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
    session: Session,
    user_id: int,
    filters: ShelfFilters | None = None,
    skip: int = 0,
    limit: int | None = None,
) -> Sequence[ShelfEntry]:
    """The user's entries matching all given filters, in the order they were added.

    ``limit=None`` means no limit.
    """
    query = _user_entries(user_id)
    if filters is not None:
        if filters.status is not None:
            query = query.where(ShelfEntry.status == filters.status)
        if filters.min_rating is not None:
            # A NULL rating never satisfies >=, so unrated entries are excluded.
            query = query.where(ShelfEntry.rating >= filters.min_rating)
        if filters.author is not None:
            query = query.where(contains_ignoring_case(Book.author, filters.author))
    query = query.order_by(ShelfEntry.id).offset(skip).limit(limit)
    return session.scalars(query).all()


def get_shelf_entry(session: Session, user_id: int, book_id: int) -> ShelfEntry:
    """The user's entry for a book. Another user's entry is reported as not found, so
    the response does not reveal what is on other shelves."""
    query = _user_entries(user_id).where(ShelfEntry.book_id == book_id)
    entry = session.scalars(query).one_or_none()
    if entry is None:
        raise ShelfEntryNotFoundError(book_id)
    return entry


def update_shelf_entry(
    session: Session, user_id: int, book_id: int, data: ShelfEntryUpdate
) -> ShelfEntry:
    entry = get_shelf_entry(session, user_id, book_id)
    # Only the fields the client sent: an omitted field stays unchanged, an explicit
    # null clears it (ShelfEntryUpdate rejects null for status).
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(entry, field, value)
    try:
        session.commit()
    except StaleDataError:
        # The UPDATE matched no row: the entry was deleted (by a concurrent request, or
        # with its book or user) after it was loaded above.
        session.rollback()
        raise ShelfEntryNotFoundError(book_id) from None
    # Re-read with the book joined in: the commit expired the entry, and serializing
    # it would otherwise reload it and lazy-load the book in separate queries. If the
    # entry was deleted right after the commit, this raises ShelfEntryNotFoundError.
    return get_shelf_entry(session, user_id, book_id)


def remove_from_shelf(session: Session, user_id: int, book_id: int) -> None:
    """Delete the user's entry; the book stays in the catalog."""
    entry = get_shelf_entry(session, user_id, book_id)
    session.delete(entry)
    session.commit()
