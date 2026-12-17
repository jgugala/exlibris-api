from collections.abc import Sequence

from fastapi import APIRouter, Depends, HTTPException, status

from exlibris.dependencies import SessionDep, get_admin
from exlibris.models import Book, User
from exlibris.routers.params import BookId, Limit, Skip
from exlibris.schemas import BookRead, BookUpdate, UserRead
from exlibris.services import books as books_service
from exlibris.services import users as users_service
from exlibris.services.exceptions import BookNotFoundError

# The router-level dependency guards every route below, including ones added later.
# Its value is not passed to the handlers; a handler that needs the admin declares
# Depends(get_admin) itself (FastAPI caches it, so it still runs once per request).
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(get_admin)])


def _book_not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Book not found")


@router.get("/users", response_model=list[UserRead])
def list_users(session: SessionDep, skip: Skip = 0, limit: Limit = 20) -> Sequence[User]:
    return users_service.list_users(session, skip=skip, limit=limit)


@router.patch("/books/{book_id}", response_model=BookRead)
def update_book(book_id: BookId, data: BookUpdate, session: SessionDep) -> Book:
    try:
        return books_service.update_book(session, book_id, data)
    except BookNotFoundError:
        raise _book_not_found() from None


@router.delete("/books/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_book(book_id: BookId, session: SessionDep) -> None:
    # Shelf entries of the book go with it (ON DELETE CASCADE, ADR 0009).
    try:
        books_service.delete_book(session, book_id)
    except BookNotFoundError:
        raise _book_not_found() from None
