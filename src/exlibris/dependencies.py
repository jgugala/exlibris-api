from collections.abc import Iterator
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from exlibris.config import Settings
from exlibris.models import User
from exlibris.services import users as users_service
from exlibris.services.security import decode_access_token


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def get_settings(request: Request) -> Settings:
    # Loaded once in the lifespan, so a missing JWT_SECRET fails at startup.
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_settings)]

# Reads "Authorization: Bearer <token>" and answers 401 when it is missing. tokenUrl
# tells Swagger UI where its "Authorize" dialog should post the login form.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/token")


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    session: SessionDep,
    settings: SettingsDep,
) -> User:
    credentials_error = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        user_id = decode_access_token(token, settings)
    except jwt.InvalidTokenError:
        raise credentials_error from None
    # A token outlives its user: an account deleted after login must not stay usable.
    user = users_service.get_user(session, user_id)
    if user is None:
        raise credentials_error
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def get_admin(user: CurrentUserDep) -> User:
    # Built on get_current_user, so a missing or invalid token still answers 401 first;
    # only an authenticated non-admin gets 403.
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin privileges required")
    return user
