from fastapi import APIRouter

from exlibris.dependencies import CurrentUserDep
from exlibris.models import User
from exlibris.schemas import UserRead

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=UserRead)
def read_me(user: CurrentUserDep) -> User:
    return user
