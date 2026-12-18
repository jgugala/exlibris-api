from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from exlibris.dependencies import SessionDep, get_current_user
from exlibris.models import Book
from exlibris.routers.params import BookId, Limit, Skip
from exlibris.schemas import BookCreate, BookFilters, BookRead
from exlibris.services import books as books_service
from exlibris.services.exceptions import BookNotFoundError, DuplicateIsbnError

# Class dependency: each BookFilters field becomes its own query parameter.
BookFiltersDep = Annotated[BookFilters, Depends()]

router = APIRouter(prefix="/books", tags=["books"])


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Book not found")


# "" rather than "/" keeps the path at /books, without a trailing-slash redirect.
# Any logged-in user may add to the catalog (ADR 0010); the handler does not use the
# user, so the check sits in the decorator instead of a parameter.
@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=BookRead,
    dependencies=[Depends(get_current_user)],
)
def create_book(data: BookCreate, session: SessionDep) -> Book:
    try:
        return books_service.create_book(session, data)
    except DuplicateIsbnError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("", response_model=list[BookRead])
def list_books(
    session: SessionDep,
    filters: BookFiltersDep,
    skip: Skip = 0,
    limit: Limit = 20,
) -> Sequence[Book]:
    return books_service.list_books(session, filters, skip=skip, limit=limit)


@router.get("/{book_id}", response_model=BookRead)
def get_book(book_id: BookId, session: SessionDep) -> Book:
    try:
        return books_service.get_book(session, book_id)
    except BookNotFoundError:
        raise _not_found() from None


# Editing and deleting books moved to /admin/books (#29).
