"""Server-side settings, read from api/.env or the process environment."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).parent.parent / ".env", extra="ignore")

    geniffy_api_key: str = ""
    anthropic_api_key: str = ""
    neon_auth_base_url: str = ""
    database_url: str = ""
    web_origin: str = "http://localhost:3000"

    @property
    def neon_auth_jwks_url(self) -> str:
        # Neon Auth publishes its signing keys at <auth url>/.well-known/jwks.json
        return self.neon_auth_base_url.rstrip("/") + "/.well-known/jwks.json"

    @property
    def neon_auth_origin(self) -> str:
        # Neon Auth JWTs use the origin (scheme + host, no path) as both iss and aud.
        parts = urlsplit(self.neon_auth_base_url)
        return f"{parts.scheme}://{parts.netloc}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
