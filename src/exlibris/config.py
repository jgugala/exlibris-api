from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """Settings needed to reach the database, and nothing else.

    Alembic migrations read only these, so running them never requires auth secrets.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./exlibris.db"


class Settings(DatabaseSettings):
    # Signs and verifies access tokens (HS256). Required: the app does not start without it.
    # 32+ characters, since a short HMAC key can be brute-forced from any issued token.
    # SecretStr keeps it out of reprs and logs.
    jwt_secret: SecretStr = Field(min_length=32)
    # Capped at a year: a larger value would overflow datetime when a token is issued.
    access_token_expire_minutes: int = Field(default=30, gt=0, le=60 * 24 * 365)
