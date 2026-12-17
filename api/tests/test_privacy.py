"""Seeing, correcting and forgetting memory, against the fake Geniffy and link table of test_memory.py (no network)."""

from copy import deepcopy

import pytest
from geniffy import APIConnectionError, Memory, Source

from app import db, memory
from tests.test_memory import api, geniffy, links  # noqa: F401 (fixtures)

DOWN = APIConnectionError("secret detail")


@pytest.fixture
def fill(api, links, geniffy):  # noqa: F811
    """Turns a user's memory on and puts two memories from one note (ids n, n+1), one from a chat (n+2) and a note that
    could not be learned in it. Returns what their space holds."""
    def _fill(user, n):
        api.user = user
        api.post("/memory/consent")
        geniffy.space(links[user])
        data = geniffy.spaces[links[user]]
        for id, kind, source in ((n, "blocker", "note"), (n + 1, "blocker", "note"), (n + 2, None, "chat")):
            data.memories.append(Memory.from_json({
                "id": id, "text": f"{user} fact {id}", "learned_at": "2026-12-14T10:00:00Z",
                "source": {"id": f"{user}-{source}", "title": f"{user}'s {source}", "labels": {"mnemo_kind": kind} if kind else {}}}))
        for source, status, labels in (("note", "learned", {"mnemo_kind": "blocker"}), ("chat", "learned", {}),
                                       ("failed", "failed", {"mnemo_kind": "stack"})):
            data.sources.append(Source(id=f"{user}-{source}", kind="note", title=f"{user}'s {source}", status=status, labels=labels))
        geniffy.calls.clear()
        return data
    return _fill


def held(data):
    return [m.id for m in data.memories], [s.id for s in data.sources]


def names(geniffy):  # noqa: F811
    return [name for _, name in geniffy.calls]


def test_no_memory_route_reaches_another_user(api, links, geniffy, fill):  # noqa: F811
    ann = fill("ann", 1)
    fill("bob", 11)
    before, bobs = deepcopy(ann), links["bob"]
    # Every route there is, as Bob, with the ids of what is Ann's and with her name wherever there is room for it.
    for route in memory.router.routes:
        for method in route.methods:
            path = route.path.format(memory_id=1, source_id="ann-failed")
            res = api.request(method, path, params={"user_id": "ann", "space_id": links["ann"]},
                              json={"kind": "stack", "text": "x", "user_id": "ann", "space_id": links["ann"]})
            assert res.status_code == (404 if "{" in route.path else 200), (method, path, res.text)
            assert "ann" not in res.text
    assert ann == before and geniffy.spaces[links["ann"]] is ann
    assert {space for space, _ in geniffy.calls} == {bobs}
    assert list(links) == ["ann"]  # the last route was "Forget me"


def test_everything_shows_notes_and_chats_with_their_source(api, geniffy, fill):  # noqa: F811
    data = fill("ann", 1)
    data.sources += [Source(id="s1", kind="note", title="Only questions", status="learned", facts=0),
                     Source(id="s2", kind="note", title="A new chat", status="reading")]
    out = api.get("/memory").json()
    assert out["memories"][1:] == [
        {"id": 2, "text": "ann fact 2", "kind": "blocker", "learned_at": "2026-12-14T10:00:00Z", "source": {"title": "ann's note", "from": "note"}},
        {"id": 3, "text": "ann fact 3", "kind": None, "learned_at": "2026-12-14T10:00:00Z", "source": {"title": "ann's chat", "from": "chat"}}]
    assert out["pending"] == [{"id": "ann-failed", "kind": "stack", "text": "ann's failed", "status": "failed"},
                              {"id": "s2", "kind": "chat", "text": "A new chat", "status": "reading"}]
    assert (out["enabled"], out["truncated"]) == (True, False)

    data.memories = data.memories[:1] * (memory.MOST + 1)
    out = api.get("/memory").json()
    assert (len(out["memories"]), out["truncated"]) == (memory.MOST, True)


def test_a_corrected_note_keeps_its_kind(api, geniffy, fill):  # noqa: F811
    data = fill("ann", 1)
    assert api.patch("/memory/1", json={"text": " Stuck on SSL "}).json() == {"kind": "blocker", "text": "Stuck on SSL", "status": "reading"}
    assert data.sources[0].labels == {"mnemo_kind": "blocker"} and data.text == "Stuck on SSL"
    assert held(data)[0] == [2, 3] and "ann-note" in held(data)[1]  # the note still has another memory


def test_a_correction_that_stops_halfway_is_not_saved_twice(api, geniffy, fill):  # noqa: F811
    data = fill("ann", 1)
    geniffy.before["memories.delete"] = lambda: (_ for _ in ()).throw(DOWN)
    assert api.patch("/memory/1", json={"text": "Stuck on SSL"}).status_code == 503
    geniffy.before.clear()
    assert api.patch("/memory/1", json={"text": "Stuck on SSL"}).status_code == 200
    assert [s.title for s in data.sources].count("Stuck on SSL") == 1 and held(data)[0] == [2, 3]


def test_a_memory_from_a_chat_is_corrected_in_place(api, geniffy, fill):  # noqa: F811
    fill("ann", 1)
    assert api.patch("/memory/3", json={"text": "I use Flask"}).json() == {"kind": "chat", "text": "I use Flask", "status": "reading"}
    assert names(geniffy) == ["memories.get", "memories.correct"]
    assert api.patch("/memory/2", json={"text": "  "}).status_code == 422


def test_a_note_or_chat_goes_with_its_last_memory(api, geniffy, fill):  # noqa: F811
    data = fill("ann", 1)
    assert api.delete("/memory/1").json() == {"deleted": True}
    assert held(data) == ([2, 3], ["ann-note", "ann-chat", "ann-failed"])
    api.delete("/memory/2")
    assert held(data) == ([3], ["ann-chat", "ann-failed"])
    data.sources[0].status = "reading"  # the chat has a new message, which is not learned yet
    api.delete("/memory/3")
    assert held(data) == ([], ["ann-chat", "ann-failed"])
    assert api.delete("/memory/3").status_code == 404
    assert api.delete("/memory/sources/ann-failed").json() == {"deleted": True}
    assert held(data) == ([], ["ann-chat"])


def test_a_note_goes_when_its_last_two_memories_are_deleted_at_once(api, geniffy, fill):  # noqa: F811
    data = fill("ann", 1)

    def other_one_first():  # both requests looked, and each saw the other's memory still there
        geniffy.before.clear()
        assert api.delete("/memory/2").status_code == 200
    geniffy.before["memories.delete"] = other_one_first
    assert api.delete("/memory/1").status_code == 200
    assert held(data) == ([3], ["ann-chat", "ann-failed"])


def test_a_source_id_cannot_change_the_address_that_is_called(api, geniffy, fill):  # noqa: F811
    fill("ann", 1)
    for id in ("a%3Flabel=x", "%2E%2E", "a%23"):
        assert api.delete(f"/memory/sources/{id}").status_code in (404, 422)
    assert geniffy.calls == []


def test_nothing_to_correct_or_delete_while_memory_is_off(api, geniffy):  # noqa: F811
    assert api.get("/memory").json() == {"enabled": False, "memories": [], "pending": [], "truncated": False}
    for res in (api.patch("/memory/1", json={"text": "x"}), api.delete("/memory/1"), api.delete("/memory/sources/s")):
        assert res.status_code == 409
    assert api.delete("/memory").json() == {"forgotten": True}
    assert geniffy.calls == []


def test_forget_me_forgets_everything_and_starts_over(api, links, geniffy, fill):  # noqa: F811
    fill("ann", 1)
    old = links["ann"]
    assert api.delete("/memory").json() == {"forgotten": True}
    assert links == {} and old not in geniffy.spaces
    assert api.get("/memory/session").json()["enabled"] is False
    assert api.delete("/memory").json() == {"forgotten": True}  # again is fine

    api.post("/memory/consent")
    assert links["ann"] != old
    assert api.get("/memory").json() == {"enabled": True, "memories": [], "pending": [], "truncated": False}
    assert api.delete("/memory").json() == {"forgotten": True}  # Geniffy never heard of this space


@pytest.mark.parametrize("failing_call", [1, 2])
def test_forget_me_never_says_it_worked_when_it_did_not(api, links, geniffy, fill, monkeypatch, failing_call):  # noqa: F811
    fill("ann", 1)
    space, unlinked, real_delete = links["ann"], [], db.delete_space
    monkeypatch.setattr(db, "delete_space", lambda *args: (unlinked.append(len(geniffy.calls)), real_delete(*args)))

    def down():
        if len(geniffy.calls) == failing_call:
            raise DOWN
    geniffy.before["forget_space"] = down
    res = api.delete("/memory")
    assert res.status_code == 503 and "secret" not in res.text
    assert links == {"ann": space}  # so that trying again has something to forget
    assert unlinked == ([] if failing_call == 1 else [1])  # Geniffy first, then the link

    geniffy.before.clear()
    assert api.delete("/memory").json() == {"forgotten": True}
    assert links == {} and space not in geniffy.spaces


@pytest.mark.parametrize("save", [
    lambda api: api.post("/memory/notes", json={"kind": "stack", "text": "late"}),
    lambda api: api.patch("/memory/1", json={"text": "late"}),
    lambda api: api.patch("/memory/3", json={"text": "late"}),
])
def test_a_save_during_forget_me_leaves_nothing_behind(api, links, geniffy, fill, monkeypatch, save):  # noqa: F811
    # "Forget me" runs from start to end just before the save reaches Geniffy, where it brings the space back.
    fill("ann", 1)
    space = links["ann"]

    def forget_first():
        geniffy.before.clear()
        api.delete("/memory")
    geniffy.before = {"memories.add": forget_first, "memories.correct": forget_first}
    assert save(api).status_code in (409, 404)  # 404: there is nothing left to correct
    assert links == {} and space not in geniffy.spaces

    # The save arrives and is checked after Geniffy forgot the space, but before the link is gone.
    fill("ann", 1)
    space, real_delete = links["ann"], db.delete_space

    def save_first(*args):
        monkeypatch.setattr(db, "delete_space", real_delete)
        fill("ann", 1)
        assert save(api).status_code == 200
        real_delete(*args)
    monkeypatch.setattr(db, "delete_space", save_first)
    assert api.delete("/memory").json() == {"forgotten": True}
    assert links == {} and space not in geniffy.spaces
