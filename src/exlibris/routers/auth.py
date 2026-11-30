from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from exlibris.dependencies import SessionDep, SettingsDep
from exlibris.models import User
from exlibris.schemas import Token, UserCreate, UserRead
from exlibris.services import users as users_service
from exlibris.services.exceptions import DuplicateEmailError
from exlibris.services.security import create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])


# response_model=UserRead filters the returned User: password_hash is not a UserRead
# field, so it never reaches the response even though the ORM object has it.
@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserRead)
def register(data: UserCreate, session: SessionDep) -> User:
    try:
        return users_service.create_user(session, data)
    except DuplicateEmailError as exc:
        # This reveals that the address has an account. Accepted for registration, where
        # hiding it would mean an email confirmation flow, which is out of scope.
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


# Form data, not JSON: that is what the OAuth2 password flow specifies, and what
# Swagger UI's "Authorize" dialog sends. The form calls the email "username".
@router.post("/token", summary="Log in and get an access token")
def issue_access_token(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
    settings: SettingsDep,
) -> Token:
    user = users_service.authenticate_user(session, form.username, form.password)
    if user is None:
        # One message for an unknown email and a wrong password, so the response does
        # not reveal which addresses have accounts.
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Token(access_token=create_access_token(user.id, settings))
