"""Mnemo API (FastAPI)."""

import logging
from contextlib import asynccontextmanager

import anthropic
import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from geniffy import GeniffyError, NotFoundError, UsageLimitError

from . import chat, db, memory
from .auth import CurrentUser, get_current_user
from .config import get_settings

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if get_settings().database_url:
        try:
            db.create_table()
        except psycopg.Error as exc:
            # "from None" and no message: psycopg can quote the connection string in it.
            raise RuntimeError(f"Could not set up the Neon table ({type(exc).__name__}). Check DATABASE_URL.") from None
    yield


app = FastAPI(title="Mnemo API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().web_origin.rstrip("/")],  # browsers send Origin without a slash
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(memory.router)
app.include_router(chat.router)


@app.exception_handler(RequestValidationError)
def bad_input(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Only what is wrong. FastAPI's own answer repeats the input, and half an emoji in it would break that answer and put
    the user's text in the log."""
    return JSONResponse({"detail": [{"msg": e["msg"]} for e in exc.errors()]}, 422)


# These log what went wrong but never the message, which can quote a user's memory or the database URL.
@app.exception_handler(GeniffyError)
def geniffy_failed(request: Request, exc: GeniffyError) -> JSONResponse:
    log.warning("Geniffy %s status=%s code=%s request=%s", type(exc).__name__, exc.status, exc.code, exc.request_id)
    if isinstance(exc, NotFoundError):
        return JSONResponse({"detail": "That memory no longer exists."}, 404)
    if isinstance(exc, UsageLimitError):
        return JSONResponse({"detail": "Memory is full for this month, so nothing new can be saved."}, 503)
    return JSONResponse({"detail": "Memory is temporarily unavailable. Try again in a moment."}, 503)


@app.exception_handler(psycopg.Error)
def database_failed(request: Request, exc: psycopg.Error) -> JSONResponse:
    log.warning("Neon %s sqlstate=%s", type(exc).__name__, exc.sqlstate)
    return JSONResponse({"detail": "Memory is temporarily unavailable. Try again in a moment."}, 503)


@app.exception_handler(anthropic.APIError)
def claude_failed(request: Request, exc: anthropic.APIError) -> JSONResponse:
    log.warning("Claude %s request=%s", type(exc).__name__, getattr(exc, "request_id", None))
    if isinstance(exc, (anthropic.RateLimitError, anthropic.OverloadedError)):
        return JSONResponse({"detail": "Claude is busy right now. Try again in a moment."}, 503)
    return JSONResponse({"detail": "Mnemo can't answer right now. Try again in a moment."}, 503)


@app.get("/health")
async def health() -> dict:  # async, so it answers even when every worker thread is busy
    return {"ok": True}


@app.get("/me")
def me(user: CurrentUser = Depends(get_current_user)) -> dict:
    """Returns the signed-in Neon Auth user, read from the verified JWT."""
    return {"id": user.id, "email": user.email, "name": user.name}
