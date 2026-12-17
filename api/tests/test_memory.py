"""Memory endpoints against a fake Geniffy and a fake link table (no network)."""

from itertools import count
from types import SimpleNamespace

import psycopg
import pytest
from fastapi.testclient import TestClient
from geniffy import APIConnectionError, Memory, NotFoundError, Source, UsageLimitError

from app import db, limits, memory
from app.auth import CurrentUser, get_current_user
from app.config import get_settings
from app.main import app

ORIGIN = get_settings().web_origin.rstrip("/")


class FakeGeniffy:
    """Keeps sources and memories per space, and records every call made to a space. `fail` is an error for every call,
    `before` has something to do before a call, by its name."""

    def __init__(self):
        self.spaces, self.calls, self.fail, self.before, self.ids = {}, [], None, {}, count(1000)

    def _call(self, space_id, name, result):
        self.calls.append((space_id, name))
        self.before.get(name, lambda: None)()
        if self.fail:
            raise self.fail
        return result()

    def space(self, space_id):
        data = self.spaces.setdefault(space_id, SimpleNamespace(sources=[], memories=[]))

        def listed(name, labels=None, limit=50, cursor=0):
            kinds = (labels or {}).get("mnemo_kind")
            items = [x for x in getattr(data, name) if not kinds
                     or (x.source if name == "memories" else x).labels.get("mnemo_kind") in (kinds if isinstance(kinds, list) else [kinds])]
            more = cursor + limit if cursor + limit < len(items) else None
            return SimpleNamespace(**{name: items[cursor:cursor + limit]}, next=more)

        def find(items, id):
            for x in items:
                if x.id == id:
                    return x
            raise NotFoundError("gone")

        def add(text, *, title=None, labels=None, external_id=None):
            data.sources[:] = [s for s in data.sources if not external_id or s.external_id != external_id]
            data.sources.insert(0, Source(id=f"s{next(self.ids)}", kind="note", title=title or text, status="reading",
                                          labels=labels or {}, external_id=external_id))
            data.text = text
            self.spaces[space_id] = data  # a save brings a forgotten space back
            return data.sources[0]

        def correct(id, text):
            data.memories.remove(find(data.memories, id))
            add(text)

        def delete_source(id):
            data.sources.remove(find(data.sources, id))
            data.memories[:] = [m for m in data.memories if m.source.id != id]

        def method(name, do):
            return lambda *args, **kw: self._call(space_id, name, lambda: do(*args, **kw))

        return SimpleNamespace(
            sources=SimpleNamespace(
                list=method("sources.list", lambda **kw: listed("sources", **kw)),
                get=method("sources.get", lambda id: find(data.sources, id)),
                delete=method("sources.delete", delete_source),
                text=method("sources.text", lambda id: f"full text of {find(data.sources, id).title}"),
            ),
            memories=SimpleNamespace(
                list=method("memories.list", lambda **kw: listed("memories", **kw)),
                iter=method("memories.iter", lambda **kw: listed("memories", limit=10_000, **kw).memories),
                get=method("memories.get", lambda id: SimpleNamespace(memory=find(data.memories, id))),
                delete=method("memories.delete", lambda id: data.memories.remove(find(data.memories, id))),
                add=method("memories.add", add),
                correct=method("memories.correct", correct),
            ),
        )

    def forget_space(self, space_id):
        def forget():
            data = self.spaces.pop(space_id, None)
            if not data or not data.sources + data.memories:
                raise NotFoundError("never heard of it")
            data.sources.clear()
            data.memories.clear()
        self._call(space_id, "forget_space", forget)


@pytest.fixture
def links(monkeypatch):
    """The memory_spaces table as a dict: user id -> space id."""
    rows, ids = {}, count()
    limits._used.clear()
    monkeypatch.setattr(memory.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(db, "get_space_id", rows.get)
    monkeypatch.setattr(db, "create_space", lambda user, space=None: rows.setdefault(user, space or f"space-{next(ids)}"))
    monkeypatch.setattr(db, "delete_space", lambda user, space: rows.get(user) == space and rows.pop(user))
    return rows


@pytest.fixture
def geniffy(monkeypatch):
    fake = FakeGeniffy()
    monkeypatch.setattr(memory, "geniffy_client", lambda: fake)
    return fake


@pytest.fixture
def api(links, geniffy):
    """A client signed in as "ann"; api.user = "bob" switches user."""
    client = TestClient(app, headers={"Origin": ORIGIN})
    client.user = "ann"
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id=client.user, email=None, name=None)
    yield client
    app.dependency_overrides.clear()


def _memory(id, kind, text="learned"):
    return Memory.from_json({"id": id, "text": text, "learned_at": "2026-12-14T10:00:00Z",
                             "source": {"id": "s", "labels": {"mnemo_kind": kind} if kind else {}}})


def test_every_route_needs_a_signed_in_user(links, geniffy):
    for route in memory.router.routes:
        for method in route.methods:
            path = route.path.format(memory_id=1, source_id="s")
            assert TestClient(app).request(method, path, json={"kind": "stack", "text": "x"}).status_code == 401, (method, path)
    assert geniffy.calls == []


def test_nothing_reaches_geniffy_without_consent(api, geniffy):
    assert api.get("/memory/session").json() == {
        "enabled": False, "returning": False, "stack": [], "attempts": [], "blockers": [], "pending": [], "stuck_on": None}
    assert api.post("/memory/notes", json={"kind": "stack", "text": "Next.js on Neon"}).status_code == 409
    assert geniffy.calls == []


def test_consent_is_idempotent(api, links):
    assert api.post("/memory/consent").json() == {"enabled": True}
    first = dict(links)
    assert api.post("/memory/consent").json() == {"enabled": True}
    assert links == first and list(links) == ["ann"]
    assert api.get("/memory/session").json()["returning"] is False


def test_note_goes_to_the_callers_own_space_with_its_label(api, links, geniffy):
    api.post("/memory/consent")
    api.user = "bob"
    api.post("/memory/consent")
    # A user id in the body must not matter: only the verified JWT says who is asking.
    saved = api.post("/memory/notes", json={"kind": "blocker", "text": "  " + "x" * 1000 + " ", "user_id": "ann"})
    assert saved.json() == {"kind": "blocker", "text": "x" * 1000, "status": "reading"}

    bob = geniffy.spaces[links["bob"]]
    assert bob.text == "x" * 1000
    assert (bob.sources[0].labels, len(bob.sources[0].title)) == ({"mnemo_kind": "blocker"}, 80)
    assert api.get("/memory/session").json()["returning"] is True
    api.user = "ann"
    assert api.get("/memory/session").json()["returning"] is False


def test_session_groups_memories_and_shows_what_is_not_learned_yet(api, links, geniffy):
    api.post("/memory/consent")
    geniffy.space(links["ann"])
    data = geniffy.spaces[links["ann"]]
    data.memories = [_memory(1, "stack"), _memory(2, "attempt"), _memory(3, "blocker"), _memory(4, None)]
    data.sources = [Source(id=s, kind="note", title=s, status=s, labels={"mnemo_kind": "attempt"})
                    for s in ("reading", "waiting", "learned", "failed")]
    data.sources.append(Source(id="empty", kind="note", title="empty", status="learned", facts=0, labels={"mnemo_kind": "stack"}))

    out = api.get("/memory/session").json()
    assert out["returning"] is True
    assert out["stack"] == [{"id": 1, "text": "learned", "learned_at": "2026-12-14T10:00:00Z"}]
    assert ([n["id"] for n in out["attempts"]], [n["id"] for n in out["blockers"]]) == ([2], [3])
    # "empty" was read but taught Geniffy nothing, so no memory will ever show it.
    assert out["pending"] == [{"kind": "attempt", "text": s, "status": s} for s in ("reading", "waiting", "failed")] + [
        {"kind": "stack", "text": "empty", "status": "learned"}]
    # Sources first, or a note learned between the two calls would be in neither list.
    assert [name for _, name in geniffy.calls] == ["sources.list", "memories.list"]


def test_stuck_on_is_the_note_itself_until_part_of_it_is_deleted(api, links, geniffy):
    api.post("/memory/consent")
    geniffy.space(links["ann"])
    data = geniffy.spaces[links["ann"]]
    data.memories = [_memory(2, "blocker", "The user uses Alembic."), _memory(1, "blocker", "The migration fails when pooled.")]
    for m in data.memories:
        m.source.id = "note"
    data.sources = [Source(id="note", kind="note", title="My migration fails when pooled", status="learned", facts=2,
                           labels={"mnemo_kind": "blocker"})]
    assert api.get("/memory/session").json()["stuck_on"] == "full text of My migration fails when pooled"

    data.sources[0].facts = 3  # it taught three things, and the user deleted one of them
    assert api.get("/memory/session").json()["stuck_on"] == "The migration fails when pooled."

    data.memories[1].source.id = "another note"  # or that one was folded into a memory of another note
    assert api.get("/memory/session").json()["stuck_on"] == "The migration fails when pooled."


def test_a_note_folded_into_another_memory_is_still_shown(api, links, geniffy):
    api.post("/memory/consent")
    geniffy.space(links["ann"])
    data = geniffy.spaces[links["ann"]]
    data.memories = [_memory(1, None, "The migration failed when pooled.")]  # a chat repeated it, so it is the chat's now
    data.sources = [Source(id=kind, kind="note", title=f"my {kind}", status="learned", facts=1, added_at="2026-12-14",
                           labels={"mnemo_kind": kind}) for kind in ("blocker", "attempt")]
    out = api.get("/memory/session").json()
    assert out["attempts"] == [{"id": "attempt", "text": "my attempt", "learned_at": "2026-12-14"}]
    assert (out["stack"], out["blockers"][0]["id"], out["stuck_on"]) == ([], "blocker", "full text of my blocker")

    # Deleting the memory that it is in now leaves the note, so "What do you remember about me?" has to offer the note too.
    assert api.delete("/memory/1").status_code == 200
    assert api.get("/memory").json()["pending"] == [
        {"id": kind, "kind": kind, "text": f"my {kind}", "status": "merged"} for kind in ("blocker", "attempt")]
    geniffy.before["sources.text"] = lambda: data.sources.pop(0)  # deleted in another tab while this page loads
    assert api.get("/memory/session").json()["stuck_on"] is None
    assert api.delete("/memory/sources/attempt").status_code == 200
    out = api.get("/memory/session").json()
    assert (out["attempts"], out["blockers"], out["returning"]) == ([], [], False)


def test_someone_who_only_chatted_is_returning_too(api, links, geniffy):
    api.post("/memory/consent")
    geniffy.space(links["ann"])
    geniffy.spaces[links["ann"]].memories = [_memory(1, None)]  # what a chat teaches has no label
    assert api.get("/memory/session").json() == {
        "enabled": True, "returning": True, "stack": [], "attempts": [], "blockers": [], "pending": [], "stuck_on": None}


@pytest.mark.parametrize("body", [{"kind": "stack", "text": "   "}, {"kind": "stack", "text": "x" * 1001},
                                  {"kind": "secret", "text": "x"}, {"kind": "stack"}])
def test_bad_notes_are_refused(api, geniffy, body):
    api.post("/memory/consent")
    assert api.post("/memory/notes", json=body).status_code == 422
    assert geniffy.calls == []


@pytest.mark.parametrize("error, status, says", [
    (NotFoundError("gone"), 404, "no longer exists"),
    (UsageLimitError("secret detail"), 503, "full for this month"),
    (APIConnectionError("secret detail"), 503, "temporarily unavailable"),
])
def test_geniffy_errors_become_short_sentences(api, geniffy, error, status, says):
    api.post("/memory/consent")
    geniffy.fail = error
    res = api.get("/memory/session")
    assert res.status_code == status and says in res.json()["detail"] and "secret" not in res.text
    assert res.headers["access-control-allow-origin"] == ORIGIN  # or the browser hides the error from the page


def test_database_errors_are_503_and_keep_the_url_private(api, monkeypatch):
    def down(user_id):
        raise psycopg.OperationalError("postgresql://user:secret@host is down")
    monkeypatch.setattr(db, "get_space_id", down)
    res = api.get("/memory/session")
    assert res.status_code == 503 and "secret" not in res.text
    assert res.headers["access-control-allow-origin"] == ORIGIN


def test_missing_config_is_named(api, links, monkeypatch):
    monkeypatch.undo()  # the real db functions and Geniffy client, with nothing configured
    for name in ("DATABASE_URL", "GENIFFY_API_KEY"):
        monkeypatch.setenv(name, "")
    get_settings.cache_clear()
    memory.geniffy_client.cache_clear()
    try:
        assert api.get("/memory/session").json() == {"detail": "DATABASE_URL is not set"}
        monkeypatch.setattr(db, "get_space_id", lambda user_id: "space")
        res = api.get("/memory/session")
        assert (res.status_code, res.json()) == (500, {"detail": "GENIFFY_API_KEY is not set"})
    finally:
        get_settings.cache_clear()


def test_bad_input_is_not_repeated(api, geniffy):
    api.post("/memory/consent")
    # Half an emoji, as when text is cut in the middle of one. It can't be encoded, so repeating it would be a 500.
    res = api.post("/memory/notes", content=r'{"kind": "stack", "text": "ZEBRA \ud83d"}', headers={"Content-Type": "application/json"})
    assert res.status_code == 422 and res.json()["detail"][0]["msg"] and "ZEBRA" not in res.text


def test_notes_and_corrections_share_an_hourly_limit(api, geniffy, monkeypatch):
    monkeypatch.setitem(limits.PER_HOUR, "notes", 2)
    clock = [1000.0]
    monkeypatch.setattr(limits, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    note = {"kind": "stack", "text": "Next.js on Neon"}
    for api.user in ("ann", "bob"):  # each has their own
        api.post("/memory/consent")
        assert [api.post("/memory/notes", json=note).status_code for _ in range(3)] == [200, 200, 429]
    assert "Try again in 60 min" in api.patch("/memory/1", json={"text": "x"}).json()["detail"]
    clock[0] += limits.HOUR
    assert api.post("/memory/notes", json=note).status_code == 200


def test_the_sql_keeps_the_first_space_and_deletes_only_the_given_one(monkeypatch):
    ran = []

    class Conn:
        __enter__ = lambda self: self
        __exit__ = lambda self, *exc: None
        execute = lambda self, sql, params=(): ran.append((sql, params))

    monkeypatch.setattr(db, "_connect", Conn)
    db.create_space("ann", "space-1")
    db.delete_space("ann", "space-1")
    (insert, inserted), (delete, deleted) = ran
    assert insert.endswith("ON CONFLICT (user_id) DO NOTHING") and inserted == ("ann", "space-1")
    assert delete.endswith("WHERE user_id = %s AND space_id = %s") and deleted == ("ann", "space-1")
