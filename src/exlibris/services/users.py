from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from exlibris.models import User
from exlibris.schemas import UserCreate
from exlibris.schemas.user import Email
from exlibris.services.exceptions import DuplicateEmailError
from exlibris.services.security import hash_password, verify_dummy_password, verify_password

_email_adapter = TypeAdapter(Email)
# Same bound as the Password schema; no stored account can have a longer password.
_MAX_PASSWORD_LENGTH = 128


def create_user(session: Session, data: UserCreate) -> User:
    # is_admin is never taken from input: UserCreate has no such field, and admins are
    # granted only by the CLI command (#29).
    user = User(email=data.email, password_hash=hash_password(data.password))
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        # The UNIQUE constraint on email is the only one that can fail here, and it also
        # covers two concurrent registrations with the same address.
        session.rollback()
        raise DuplicateEmailError(data.email) from None
    session.refresh(user)
    return user


def get_user(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)


def authenticate_user(session: Session, email: str, password: str) -> User | None:
    """Return the user for valid credentials, None otherwise, without saying which part
    was wrong."""
    if len(password) > _MAX_PASSWORD_LENGTH:
        # Rejected before hashing: it cannot match, and it caps the work per request.
        return None
    try:
        # The same normalization as at registration (lowercase, then email-validator),
        # so the lookup matches the stored form.
        normalized = _email_adapter.validate_python(email)
    except ValidationError:
        user = None
    else:
        user = session.scalars(select(User).where(User.email == normalized)).one_or_none()
    if user is None:
        verify_dummy_password(password)
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user
