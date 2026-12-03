from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from exlibris.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from exlibris.models.book import Book
    from exlibris.models.user import User


class ReadingStatus(StrEnum):
    WANT_TO_READ = "want_to_read"
    READING = "reading"
    READ = "read"


class ShelfEntry(TimestampMixin, Base):
    """A book on one user's shelf, with that user's reading status, rating and review."""

    __tablename__ = "shelf_entries"
    # One entry per user and book; it also serves lookups by user (leftmost column).
    __table_args__ = (UniqueConstraint("user_id", "book_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # ON DELETE CASCADE: deleting a user or a book removes its shelf entries in the
    # database, which SQLite enforces only with PRAGMA foreign_keys=ON (database.py).
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Indexed so the cascade on deleting a book does not scan the whole table.
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    status: Mapped[ReadingStatus] = mapped_column(
        # Store enum values ("want_to_read"), not member names ("WANT_TO_READ").
        Enum(ReadingStatus, native_enum=False, values_callable=lambda e: [m.value for m in e]),
        default=ReadingStatus.WANT_TO_READ,
    )
    rating: Mapped[int | None]
    review: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User] = relationship(back_populates="shelf_entries")
    # No back-reference on Book: the catalog does not need to know about shelves.
    book: Mapped[Book] = relationship()
