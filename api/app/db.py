"""The one table in Neon: which Geniffy space belongs to which signed-in user.

A row exists only if the user turned memory on. No row means no consent, so nothing is saved or recalled.
"""

from uuid import uuid4

import psycopg
from fastapi import HTTPException, status

from .config import get_settings


def _connect() -> psycopg.Connection:
    # One short connection per request: Neon's pooler does the pooling, and a pool in here would hold on to
    # connections that go stale when Neon suspends an idle compute. Prepared statements don't suit the pooler.
    url = get_settings().database_url
    if not url:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "DATABASE_URL is not set")
    return psycopg.connect(url, prepare_threshold=None, connect_timeout=10)


def create_table() -> None:
    with _connect() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS memory_spaces ("
            "user_id text PRIMARY KEY, space_id text NOT NULL UNIQUE, consented_at timestamptz NOT NULL DEFAULT now())"
        )


def get_space_id(user_id: str) -> str | None:
    with _connect() as conn:
        row = conn.execute("SELECT space_id FROM memory_spaces WHERE user_id = %s", (user_id,)).fetchone()
    return row[0] if row else None


def create_space(user_id: str, space_id: str | None = None) -> None:
    """Links the user to a fresh, random space, or to the given one. Does nothing if they have one, even when two requests race."""
    with _connect() as conn:
        conn.execute(
            "INSERT INTO memory_spaces (user_id, space_id) VALUES (%s, %s) ON CONFLICT (user_id) DO NOTHING",
            (user_id, space_id or uuid4().hex),
        )


def delete_space(user_id: str, space_id: str) -> None:
    """Removes the link, unless the user has turned memory on again since and it names a newer space."""
    with _connect() as conn:
        conn.execute("DELETE FROM memory_spaces WHERE user_id = %s AND space_id = %s", (user_id, space_id))
