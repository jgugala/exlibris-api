import pytest
from pydantic import ValidationError

from exlibris.config import Settings


def test_settings_missing_jwt_secret_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_short_jwt_secret_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "x" * 31)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_jwt_secret_hidden_in_repr() -> None:
    settings = Settings(_env_file=None)

    assert settings.jwt_secret.get_secret_value() not in repr(settings)


@pytest.mark.parametrize("minutes", ["0", str(60 * 24 * 365 + 1)])
def test_settings_token_lifetime_out_of_range_fails(
    monkeypatch: pytest.MonkeyPatch, minutes: str
) -> None:
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", minutes)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
