from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from exlibris.schemas.types import ISBN, Pages, ShortText


class BookCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isbn: ISBN
    title: ShortText
    author: ShortText
    pages: Pages | None = None


def _drop_default(schema: dict[str, Any]) -> None:
    schema.pop("default", None)


# Omittable but not nullable: the None default is not validated, so omitting the field
# works while an explicit null fails validation. The default is hidden from the JSON
# schema, where "default": null would contradict the non-nullable type.
_OMITTABLE = {"default": None, "json_schema_extra": _drop_default}


class BookUpdate(BaseModel):
    """Partial update for PATCH; dump with ``exclude_unset=True``.

    ``isbn`` is immutable, so sending it is rejected by ``extra="forbid"``.
    ``title`` and ``author`` may be omitted but not set to null (the columns are
    NOT NULL); a null ``pages`` clears the value.
    """

    model_config = ConfigDict(extra="forbid")

    title: ShortText = Field(**_OMITTABLE)
    author: ShortText = Field(**_OMITTABLE)
    pages: Pages | None = None


class BookRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    isbn: str
    title: str
    author: str
    pages: int | None
    created_at: datetime
