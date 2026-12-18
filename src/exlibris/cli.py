"""Administrative commands run on the server, outside the API.

Usage: ``uv run exlibris grant-admin <email>``
(or ``uv run python -m exlibris.cli grant-admin <email>``).
"""

import argparse
import sys
from collections.abc import Sequence

from sqlalchemy.orm import Session

from exlibris.config import DatabaseSettings
from exlibris.database import create_db_engine
from exlibris.services import users as users_service
from exlibris.services.exceptions import UserNotFoundError


def _grant_admin(session: Session, email: str) -> int:
    try:
        user = users_service.grant_admin(session, email)
    except UserNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"{user.email} is now an admin")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="exlibris", description="Ex Libris admin commands.")
    commands = parser.add_subparsers(dest="command", required=True)
    grant = commands.add_parser(
        "grant-admin",
        help="Give an existing user admin privileges.",
        description="Give an existing user admin privileges. The user must register first.",
    )
    grant.add_argument("email")
    args = parser.parse_args(argv)

    # Only the database settings: granting an admin does not need JWT_SECRET.
    engine = create_db_engine(DatabaseSettings().database_url)
    try:
        with Session(engine) as session:
            return _grant_admin(session, args.email)
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
