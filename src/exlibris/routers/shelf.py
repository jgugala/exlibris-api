from collections.abc import Sequence

from fastapi import APIRouter, HTTPException, status

from exlibris.dependencies import CurrentUserDep, SessionDep
from exlibris.models import ShelfEntry
from exlibris.routers.params import BookId, Limit, Skip
from exlibris.schemas import ShelfEntryCreate, ShelfEntryRead
from exlibris.services import shelf as shelf_service
from exlibris.services.exceptions import (
    BookNotFoundError,
    DuplicateShelfEntryError,
    ShelfEntryNotFoundError,
)

# Every handler declares CurrentUserDep: it needs the user to scope the query, and the
# dependency answers 401 before the handler runs when the token is missing or invalid.
router = APIRouter(prefix="/me/shelf", tags=["shelf"])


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
    skip: Skip = 0,
    limit: Limit = 20,
) -> Sequence[ShelfEntry]:
    return shelf_service.list_shelf(session, user.id, skip=skip, limit=limit)


@router.get("/{book_id}", response_model=ShelfEntryRead)
def get_shelf_entry(book_id: BookId, user: CurrentUserDep, session: SessionDep) -> ShelfEntry:
    try:
        return shelf_service.get_shelf_entry(session, user.id, book_id)
    except ShelfEntryNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
