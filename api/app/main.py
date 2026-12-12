"""Mnemo API (FastAPI)."""

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .auth import CurrentUser, get_current_user
from .config import get_settings

app = FastAPI(title="Mnemo API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().web_origin],
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/me")
def me(user: CurrentUser = Depends(get_current_user)) -> dict:
    """Returns the signed-in Neon Auth user, read from the verified JWT."""
    return {"id": user.id, "email": user.email, "name": user.name}
