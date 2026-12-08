from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from exlibris.schemas.types import ISBN, OMITTABLE, Pages, ShortText


class BookCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isbn: ISBN
    title: ShortText
    author: ShortText
    pages: Pages | None = None


class BookUpdate(BaseModel):
    """Partial update for PATCH; dump with ``exclude_unset=True``.

    ``isbn`` is immutable, so sending it is rejected by ``extra="forbid"``.
    ``title`` and ``author`` may be omitted but not set to null (the columns are
    NOT NULL); a null ``pages`` clears the value.
    """

    model_config = ConfigDict(extra="forbid")

    title: ShortText = Field(**OMITTABLE)
    author: ShortText = Field(**OMITTABLE)
    pages: Pages | None = None


class BookRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    isbn: str
    title: str
    author: str
    pages: int | None
    created_at: datetime
