"""What Mnemo remembers about the signed-in user: one Geniffy space each, linked to them in Neon (db.py)."""

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from functools import lru_cache
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Path, status
from geniffy import Geniffy, GeniffyError, Memory, NotFoundError, Source
from pydantic import BaseModel, StringConstraints

from . import db, limits
from .auth import CurrentUser, get_current_user
from .config import get_settings

log = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/memory")

LABEL = "mnemo_kind"  # the label on every note we save, and the list each kind goes in
GROUPS = {"stack": "stack", "attempt": "attempts", "blocker": "blockers"}
MOST = 500  # the most memories, and the most notes and chats, that GET /memory reads

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class NoteIn(BaseModel):
    kind: Literal["stack", "attempt", "blocker"]
    text: Text


class CorrectionIn(BaseModel):
    text: Text


@lru_cache
def geniffy_client() -> Geniffy:
    """The app's one Geniffy client. Always call .space(...) on it: without a space it reads our own memory."""
    key = get_settings().geniffy_api_key
    if not key:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "GENIFFY_API_KEY is not set")
    # One retry, not the SDK's two: each can take the full timeout, and a person is waiting for the page.
    return Geniffy(api_key=key, timeout=10, max_retries=1)


def get_space_id(user: CurrentUser = Depends(get_current_user)) -> str | None:
    """The caller's own space, or None while their memory is off."""
    return db.get_space_id(user.id)


def memory_on(space_id: str | None = Depends(get_space_id)) -> str:
    """The caller's own space, for what can't be done while their memory is off."""
    if space_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Memory is off. Turn it on first.")
    return space_id


def forget_late_save(user_id: str, space_id: str) -> bool:
    """Call after every save. If the user pressed "Forget me" in the meantime, the save brought their old space back:
    forgets it again and returns True."""
    late = False
    for wait in (1, 3, None):  # seconds. Nothing points to a forgotten space any more, so this is the last chance
        try:
            late = db.get_space_id(user_id) != space_id
            if late:
                _forget_space(space_id)
            break
        except (psycopg.Error, GeniffyError) as exc:
            if wait:
                time.sleep(wait)
            else:  # with the id, which is random, so that we can forget it by hand
                log.error("Space %s may have to be forgotten again: %s", space_id, type(exc).__name__)
    return late


@contextmanager
def _saving(user_id: str, space_id: str) -> Iterator[None]:
    """Goes around every save, so that "Forget me" in another tab wins from it."""
    try:
        yield
    finally:  # also when it failed: a save that timed out may still have arrived
        late = forget_late_save(user_id, space_id)
    if late:
        raise HTTPException(status.HTTP_409_CONFLICT, "Memory was turned off, so this was not saved.")


def _forget_space(space_id: str) -> None:
    with suppress(NotFoundError):  # nothing was ever saved in it, or it is forgotten already
        geniffy_client().forget_space(space_id)


def _title(text: str) -> str:
    """How a note is shown while it is pending; 80 characters is what Geniffy's own SDK sends at most."""
    return text if len(text) <= 80 else text[:79] + "…"


def _kind(source) -> str | None:
    """stack, attempt or blocker for what came from a note. None for what came from a chat: those have no label."""
    kind = source.labels.get(LABEL) if source else None
    return kind if kind in GROUPS else None


def _pending(source: Source) -> dict | None:
    """A note or chat that is not a memory (yet), or None once it is."""
    kind = _kind(source)
    # Also notes that failed or taught Geniffy nothing (0 facts): they never become a memory, and would just vanish.
    # A chat that taught nothing is normal, most questions don't.
    if source.status == "learned" and not (kind and source.facts == 0):
        return None
    return {"kind": kind or "chat", "text": source.title, "status": source.status}


def _merged(sources: list[Source], memories: list[Memory]) -> list[Source]:
    """Notes without a memory of their own. Geniffy folds a fact that another note or chat repeats into one memory, which
    then belongs to the other one, so a note can lose them all. It is still saved, so it has to be shown, and deletable.
    (If the user had deleted its memories, the note would be gone too, see _forget().)"""
    learned_from = {m.source.id for m in memories if m.source}
    return [s for s in sources if _kind(s) and s.status == "learned" and s.facts and s.id not in learned_from]


def _stuck_on(space: Geniffy, sources: list[Source], memories: list[Memory]) -> str | None:
    """What the user was last stuck on. Geniffy splits one note into several memories ("uses Alembic", "the migration
    fails"), so the newest memory alone can miss the point: give the user's own words."""
    note = next((s for s in sources if _kind(s) == "blocker" and s.status == "learned" and s.facts), None)
    if not note:
        return None
    left = sum(1 for m in memories if m.source and m.source.id == note.id)
    if left in (0, note.facts):  # 0: all of it was folded into other memories, see _merged()
        try:
            return space.sources.text(note.id)
        except NotFoundError:  # the user deleted it just now
            return None
    # Part of it was folded, or deleted by the user. Don't bring back what was deleted: take the memory that is most like
    # the note. From all of them, because a folded one belongs to another note.
    words = set(note.title.lower().split())
    return max(memories, key=lambda m: len(words & set(m.text.lower().split()))).text


@router.post("/consent")
def consent(user: CurrentUser = Depends(get_current_user)) -> dict:
    db.create_space(user.id)
    return {"enabled": True}


@router.get("/session")
def session(space_id: str | None = Depends(get_space_id)) -> dict:
    """Where the user left off, read at the start of every visit."""
    out = {"enabled": space_id is not None, "returning": False, "stack": [], "attempts": [], "blockers": [], "pending": [],
           "stuck_on": None}
    if space_id is None:
        return out
    space = geniffy_client().space(space_id)
    # Sources first: a note learned between the two calls then shows twice for a moment, instead of not at all.
    # ponytail: the newest 100 of each, page through .next if people save more than that
    # Only notes: chats (chat.py) are saved without our label, and would push notes out of those 100.
    notes = {LABEL: list(GROUPS)}
    sources = space.sources.list(limit=100, labels=notes).sources
    memories = space.memories.list(limit=100, labels=notes).memories
    out["pending"] = [p for s in sources if (p := _pending(s))]
    for m in memories:
        if kind := _kind(m.source):
            out[GROUPS[kind]].append({"id": m.id, "text": m.text, "learned_at": m.learned_at})
    for s in _merged(sources, memories):
        out[GROUPS[_kind(s)]].append({"id": s.id, "text": s.title, "learned_at": s.added_at})
    out["stuck_on"] = _stuck_on(space, sources, memories)
    out["returning"] = bool(memories or out["pending"] or space.memories.list(limit=1).memories)  # or only chatted
    return out


@router.post("/notes")
def add_note(note: NoteIn, user: CurrentUser = Depends(get_current_user), space_id: str = Depends(memory_on)) -> dict:
    """Saves a note and returns at once. Geniffy learns from it later, so until then it is only in "pending"."""
    limits.count(user.id, "notes")
    space = geniffy_client().space(space_id)
    with _saving(user.id, space_id):
        source = space.memories.add(note.text, title=_title(note.text), labels={LABEL: note.kind})
    return {"kind": note.kind, "text": note.text, "status": source.status}


# ── "What do you remember about me?" ─────────────────────────────────────────────────────────────────────────────
def _newest(list_page: Callable, name: str) -> tuple[list, bool]:
    """The newest MOST of what a Geniffy list holds, and whether there is more."""
    items, cursor = [], 0
    while cursor is not None and len(items) < MOST:
        page = list_page(limit=100, cursor=cursor)
        items += getattr(page, name)
        cursor = page.next
    return items, cursor is not None


@router.get("")
def everything(space_id: str | None = Depends(get_space_id)) -> dict:
    """Every memory, from notes and from chats, and every note or chat that is not learned (yet), or was merged."""
    if space_id is None:
        return {"enabled": False, "memories": [], "pending": [], "truncated": False}
    space = geniffy_client().space(space_id)
    sources, more_sources = _newest(space.sources.list, "sources")  # first, for the same reason as in session()
    memories, more_memories = _newest(space.memories.list, "memories")
    # ponytail: none past MOST memories, because a note's own memory may then be among those that were not read
    merged = [] if more_memories else _merged(sources, memories)
    return {
        "enabled": True,
        "memories": [
            {"id": m.id, "text": m.text, "kind": _kind(m.source), "learned_at": m.learned_at,
             "source": {"title": m.source.title if m.source else "", "from": "note" if _kind(m.source) else "chat"}}
            for m in memories
        ],
        "pending": [{"id": s.id, **p} for s in sources if (p := _pending(s))]
        + [{"id": s.id, "kind": _kind(s), "text": s.title, "status": "merged"} for s in merged],
        "truncated": more_sources or more_memories,
    }


# In all of these the space is the caller's own, so the id of someone else's memory is simply not found (404).
@router.patch("/{memory_id}")
def correct(
    memory_id: int, body: CorrectionIn, user: CurrentUser = Depends(get_current_user), space_id: str = Depends(memory_on)
) -> dict:
    """Corrects one memory. Geniffy learns the right version like a new note, so it comes back as pending."""
    limits.count(user.id, "notes")
    space = geniffy_client().space(space_id)
    old = space.memories.get(memory_id).memory
    kind = _kind(old.source)
    state = "reading"
    with _saving(user.id, space_id):
        if kind:
            # correct() would learn it from a source of its own, without our label, and the user's stack, attempts or
            # blockers would lose it. So save it as a note, then forget the old one. If that second step fails, trying
            # again doesn't save it twice: the external_id is the same.
            labels, external_id = {LABEL: kind}, f"correction-{memory_id}"
            state = space.memories.add(body.text, title=_title(body.text), labels=labels, external_id=external_id).status
            _forget(space, old)
        else:
            space.memories.correct(memory_id, body.text)
    return {"kind": kind or "chat", "text": body.text, "status": state}


@router.delete("/{memory_id}")
def forget_one(memory_id: int, space_id: str = Depends(memory_on)) -> dict:
    space = geniffy_client().space(space_id)
    _forget(space, space.memories.get(memory_id).memory)
    return {"deleted": True}


def _forget(space: Geniffy, memory: Memory) -> None:
    """Deletes a memory. With the last one from a note or chat that goes too, or its words would stay with Geniffy."""
    _forget_emptied_source(space, memory)  # first: if this fails, the memory is still there to try again with
    with suppress(NotFoundError):  # it went with its source
        space.memories.delete(memory.id)
    _forget_emptied_source(space, memory)  # again: of two deleted at the same moment, each still saw the other one


def _forget_emptied_source(space: Geniffy, memory: Memory) -> None:
    source = memory.source
    if not source or not source.id:
        return
    same_labels = space.memories.iter(labels=source.labels)
    if not any(m.source and m.source.id == source.id and m.id != memory.id for m in same_labels):
        with suppress(NotFoundError):
            if space.sources.get(source.id).done:  # a chat can have a new message that is not learned yet
                space.sources.delete(source.id)


@router.delete("/sources/{source_id}")
def forget_source(
    # The SDK puts the id in the address it calls as it is, so nothing that could change that address.
    source_id: Annotated[str, Path(pattern=r"^\w[\w.:-]*$", max_length=200)],
    space_id: str = Depends(memory_on),
) -> dict:
    """Deletes a note or chat by its id in "pending", with all that was learned from it: the way to get rid of one that
    never became a memory."""
    geniffy_client().space(space_id).sources.delete(source_id)
    return {"deleted": True}


@router.delete("")
def forget_me(user: CurrentUser = Depends(get_current_user), space_id: str | None = Depends(get_space_id)) -> dict:
    """"Forget me": deletes all that Geniffy holds about the user, then the link to it, which turns their memory off."""
    if space_id:
        _forget_space(space_id)  # if this fails the link stays, so the user can try again
        db.delete_space(user.id, space_id)
        # A save between those two lines still found its link in place, so forget_late_save() left it alone. Now that
        # the link is gone, one more time catches it.
        try:
            _forget_space(space_id)
        except GeniffyError:
            db.create_space(user.id, space_id)  # or trying again would find nothing to forget, and say it worked
            raise
    return {"forgotten": True}
