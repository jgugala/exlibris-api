from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from exlibris.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from exlibris.models.shelf import ShelfEntry


class User(TimestampMixin, Base):
    __tablename__ = "users"
    # Without AUTOINCREMENT, SQLite reuses the id of the newest user after it is deleted,
    # and a token issued to the deleted user (sub = id) would then log in as the new one.
    # SQLite reflection does not see this option, so a batch migration that rebuilds
    # the table must pass table_kwargs={"sqlite_autoincrement": True}.
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    # Stored lowercase (UserCreate normalizes it), so the UNIQUE constraint alone rejects
    # the same address in a different case. 320 is the RFC 5321 maximum length.
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(default=False)

    # passive_deletes: the database cascade removes the entries, so deleting a user
    # through the ORM does not load them first; delete-orphan matches that behaviour.
    shelf_entries: Mapped[list[ShelfEntry]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
