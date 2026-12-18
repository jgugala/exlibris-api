from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from exlibris.cli import main
from exlibris.models import User


def is_admin(session: Session, email: str) -> bool:
    session.expire_all()
    return session.scalars(select(User.is_admin).where(User.email == email)).one()


def test_grant_admin_makes_user_admin(
    register_user: Callable[..., Any], db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    register_user(email="ann@example.com")

    exit_code = main(["grant-admin", "ann@example.com"])

    assert exit_code == 0
    assert capsys.readouterr().out == "ann@example.com is now an admin\n"
    assert is_admin(db_session, "ann@example.com")


def test_grant_admin_matches_email_ignoring_case(
    register_user: Callable[..., Any], db_session: Session
) -> None:
    register_user(email="ann@example.com")

    exit_code = main(["grant-admin", "Ann@Example.COM"])

    assert exit_code == 0
    assert is_admin(db_session, "ann@example.com")


def test_grant_admin_twice_is_not_an_error(
    register_user: Callable[..., Any], db_session: Session
) -> None:
    register_user(email="ann@example.com")
    main(["grant-admin", "ann@example.com"])

    exit_code = main(["grant-admin", "ann@example.com"])

    assert exit_code == 0
    assert is_admin(db_session, "ann@example.com")


def test_grant_admin_changes_only_the_named_user(
    register_user: Callable[..., Any], db_session: Session
) -> None:
    register_user(email="ann@example.com")
    register_user(email="bob@example.com")

    main(["grant-admin", "ann@example.com"])

    assert not is_admin(db_session, "bob@example.com")


@pytest.mark.parametrize("email", ["nobody@example.com", "not-an-email"])
def test_grant_admin_unknown_email_exits_1(
    schema: None, email: str, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = main(["grant-admin", email])

    assert exit_code == 1
    assert capsys.readouterr().err == f"Error: No user with email {email}\n"


def test_grant_admin_does_not_need_jwt_secret(
    register_user: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    register_user(email="ann@example.com")
    monkeypatch.delenv("JWT_SECRET")

    assert main(["grant-admin", "ann@example.com"]) == 0


@pytest.mark.parametrize("argv", [[], ["grant-admin"], ["unknown-command"]])
def test_cli_invalid_arguments_exit_2(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(argv)

    assert exc_info.value.code == 2
