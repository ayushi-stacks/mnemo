"""Checks JWT verification against a locally generated Ed25519 key (no network)."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.auth import verify_token
from app.config import Settings

ORIGIN = "https://ep-test.neonauth.us-east-1.aws.neon.tech"
SETTINGS = Settings(neon_auth_base_url=f"{ORIGIN}/neondb/auth", _env_file=None)


class FakeJWKClient:
    def __init__(self, public_key):
        self._key = public_key

    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": self._key})()


def _token(private_key, **overrides):
    now = int(time.time())
    claims = {"sub": "user-123", "email": "dev@example.com", "name": "Dev",
              "iss": ORIGIN, "aud": ORIGIN, "iat": now, "exp": now + 900, **overrides}
    return jwt.encode(claims, private_key, algorithm="EdDSA")


@pytest.fixture
def keys():
    priv = Ed25519PrivateKey.generate()
    return priv, FakeJWKClient(priv.public_key())


def test_valid_token(keys):
    priv, client = keys
    user = verify_token(_token(priv), SETTINGS, client)
    assert (user.id, user.email) == ("user-123", "dev@example.com")


def test_origin_derived_from_base_url():
    assert SETTINGS.neon_auth_origin == ORIGIN
    assert SETTINGS.neon_auth_jwks_url == f"{ORIGIN}/neondb/auth/.well-known/jwks.json"


@pytest.mark.parametrize("override", [{"aud": "https://evil.example"}, {"iss": "https://evil.example"},
                                      {"exp": int(time.time()) - 10}])
def test_rejects_bad_claims(keys, override):
    priv, client = keys
    with pytest.raises(jwt.PyJWTError):
        verify_token(_token(priv, **override), SETTINGS, client)


def test_rejects_other_key(keys):
    _, client = keys
    with pytest.raises(jwt.PyJWTError):
        verify_token(_token(Ed25519PrivateKey.generate()), SETTINGS, client)
