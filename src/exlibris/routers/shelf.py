from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from exlibris.dependencies import CurrentUserDep, SessionDep
from exlibris.models import ShelfEntry
from exlibris.routers.params import BookId, Limit, Skip
from exlibris.schemas import ShelfEntryCreate, ShelfEntryRead, ShelfEntryUpdate, ShelfFilters
from exlibris.services import shelf as shelf_service
from exlibris.services.exceptions import (
    BookNotFoundError,
    DuplicateShelfEntryError,
    ShelfEntryNotFoundError,
)

# Every handler declares CurrentUserDep: it needs the user to scope the query, and the
# dependency answers 401 before the handler runs when the token is missing or invalid.
router = APIRouter(prefix="/me/shelf", tags=["shelf"])

# Class dependency: each ShelfFilters field becomes its own query parameter.
ShelfFiltersDep = Annotated[ShelfFilters, Depends()]


def _not_found(exc: ShelfEntryNotFoundError) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ShelfEntryRead)
def add_to_shelf(data: ShelfEntryCreate, user: CurrentUserDep, session: SessionDep) -> ShelfEntry:
    try:
        return shelf_service.add_to_shelf(session, user.id, data)
    except BookNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Book not found") from None
    except DuplicateShelfEntryError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("", response_model=list[ShelfEntryRead])
def list_shelf(
    user: CurrentUserDep,
    session: SessionDep,
    filters: ShelfFiltersDep,
    skip: Skip = 0,
    limit: Limit = 20,
) -> Sequence[ShelfEntry]:
    return shelf_service.list_shelf(session, user.id, filters, skip=skip, limit=limit)


@router.get("/{book_id}", response_model=ShelfEntryRead)
def get_shelf_entry(book_id: BookId, user: CurrentUserDep, session: SessionDep) -> ShelfEntry:
    try:
        return shelf_service.get_shelf_entry(session, user.id, book_id)
    except ShelfEntryNotFoundError as exc:
        raise _not_found(exc) from None


@router.patch("/{book_id}", response_model=ShelfEntryRead)
def update_shelf_entry(
    book_id: BookId, data: ShelfEntryUpdate, user: CurrentUserDep, session: SessionDep
) -> ShelfEntry:
    try:
        return shelf_service.update_shelf_entry(session, user.id, book_id, data)
    except ShelfEntryNotFoundError as exc:
        raise _not_found(exc) from None


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_shelf(book_id: BookId, user: CurrentUserDep, session: SessionDep) -> None:
    try:
        shelf_service.remove_from_shelf(session, user.id, book_id)
    except ShelfEntryNotFoundError as exc:
        raise _not_found(exc) from None
