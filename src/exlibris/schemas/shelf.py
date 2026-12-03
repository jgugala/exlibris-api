from datetime import datetime

from pydantic import BaseModel, ConfigDict

from exlibris.models import ReadingStatus
from exlibris.schemas.book import BookRead
from exlibris.schemas.types import Id, LongText, Rating


class ShelfEntryCreate(BaseModel):
    # extra="forbid" also rejects user_id: the owner always comes from the token.
    model_config = ConfigDict(extra="forbid")

    book_id: Id
    status: ReadingStatus = ReadingStatus.WANT_TO_READ
    rating: Rating | None = None
    review: LongText | None = None


class ShelfEntryRead(BaseModel):
    """A shelf entry with its book nested.

    No id or user_id: entries are addressed by book (/me/shelf/{book_id}) and always
    belong to the caller (ADR 0005, ADR 0009).
    """

    model_config = ConfigDict(from_attributes=True)

    status: ReadingStatus
    rating: int | None
    review: str | None
    created_at: datetime
    book: BookRead
