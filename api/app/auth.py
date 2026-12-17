"""Verify Neon Auth (Better Auth) JWTs sent by the Next.js app.

The browser gets a short-lived JWT from Neon Auth and sends it as
`Authorization: Bearer <token>`. We check its signature against Neon Auth's
public JWKS (EdDSA / Ed25519) and its issuer/audience (the auth origin).
Docs: https://neon.com/docs/auth/guides/plugins/jwt
"""

import logging
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import Settings, get_settings

log = logging.getLogger("uvicorn.error")
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str | None
    name: str | None


@lru_cache
def _jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    # Caches keys in memory and refetches when it sees an unknown key id.
    return jwt.PyJWKClient(jwks_url, cache_keys=True)


def verify_token(token: str, settings: Settings, jwks_client: jwt.PyJWKClient | None = None) -> CurrentUser:
    client = jwks_client or _jwks_client(settings.neon_auth_jwks_url)
    signing_key = client.get_signing_key_from_jwt(token)
    claims = jwt.decode(
        token,
        key=signing_key.key,
        algorithms=["EdDSA"],
        issuer=settings.neon_auth_origin,
        audience=settings.neon_auth_origin,
        leeway=30,  # seconds; our clock and Neon's drift, and a fresh token's iat can look "in the future"
        options={"require": ["sub", "exp", "iss", "aud"]},
    )
    return CurrentUser(id=claims["sub"], email=claims.get("email"), name=claims.get("name"))


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    if not settings.neon_auth_base_url:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "NEON_AUTH_BASE_URL is not set")
    try:
        return verify_token(creds.credentials, settings)
    except jwt.PyJWKClientConnectionError as exc:
        # Neon Auth's key server is unreachable: our problem, not a bad token.
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Sign-in check is temporarily unavailable, try again") from exc
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        log.warning("Refused a token: %r", exc)  # PyJWT's reason helps us, not the person reading the page
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your sign-in could not be verified.") from exc
