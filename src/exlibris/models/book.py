from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from exlibris.models.base import Base, TimestampMixin


class Book(TimestampMixin, Base):
    """A shared catalog entry (ADR 0002); per-user reading data lives in ShelfEntry."""

    __tablename__ = "books"

    id: Mapped[int] = mapped_column(primary_key=True)
    isbn: Mapped[str] = mapped_column(String(13), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    author: Mapped[str] = mapped_column(String(255))
    pages: Mapped[int | None]
