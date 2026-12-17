"""The docs assistant, with the real Geniffy and Anthropic SDKs talking to fake servers (no network)."""

import json
from types import SimpleNamespace

import anthropic
import httpx
import httpx2
import psycopg
import pytest
from fastapi.testclient import TestClient
from geniffy import Geniffy

from app import chat, db, docs, limits, memory
from app.auth import CurrentUser, get_current_user
from app.main import app
from tests.test_memory import ORIGIN, links  # noqa: F401 (a fixture)

CHAT_ID = "6f1c2b1e-58a5-4a51-9e0b-0d5a3f8f4a11"


def _event(kind, **data):
    return f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n"


def _sse(words, end):
    """An answer as Claude streams it. `end` is a stop reason, or "overloaded" for an error in the middle."""
    start = {"id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "content": [],
             "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}
    yield _event("message_start", message=start)
    yield _event("content_block_start", index=0, content_block={"type": "text", "text": ""})
    for word in words:
        yield _event("content_block_delta", index=0, delta={"type": "text_delta", "text": word})
    if end == "overloaded":
        yield _event("error", error={"type": "overloaded_error", "message": "Overloaded"})
        return
    yield _event("content_block_stop", index=0)
    yield _event("message_delta", delta={"stop_reason": end, "stop_sequence": None}, usage={"output_tokens": 2})
    yield _event("message_stop")


@pytest.fixture
def world(links, monkeypatch):  # noqa: F811
    """What the fake servers do, what they were asked, and `ask` to send a chat as "ann"."""
    w = SimpleNamespace(links=links, words=["Use the ", "pooled string."], end="end_turn", claude_status=200,
                        geniffy_status=200, claude=[], geniffy=[], during=lambda: None, forget_fails=[])

    def claude(request):
        w.claude.append(json.loads(request.content))
        if w.claude_status != 200:
            return httpx2.Response(w.claude_status, json={"type": "error", "error": {"type": "x", "message": "secret"}})
        w.during()
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content="".join(_sse(w.words, w.end)))

    def geniffy(request):
        body = json.loads(request.content) if request.content else None
        w.geniffy.append((request.method, request.url.path, request.headers.get("x-geniffy-space"), body))
        status = w.geniffy_status
        if request.method == "DELETE" and w.forget_fails:
            status = w.forget_fails.pop(0)
        if status != 200:
            return httpx.Response(status, json={})
        return httpx.Response(200, json={"briefing": "- Django fails with SSL", "source": {"id": "s", "status": "reading"}})

    claude_client = anthropic.Anthropic(api_key="x", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(claude)))
    geniffy_client = Geniffy(api_key="x", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(geniffy)))
    monkeypatch.setattr(chat, "claude_client", lambda: claude_client)
    for module in (chat, memory):
        monkeypatch.setattr(module, "geniffy_client", lambda: geniffy_client)
    monkeypatch.setattr(docs, "load", lambda: "THE DOCS")
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id="ann", email=None, name=None)
    http = TestClient(app, headers={"Origin": ORIGIN}, raise_server_exceptions=False)
    w.ask = lambda *messages, **body: http.post("/chat", json={
        "chat_id": CHAT_ID, "messages": [{"role": r, "content": c} for r, c in messages or [("user", "Why does SSL fail?")]], **body})
    yield w
    app.dependency_overrides.clear()
    assert limits._open["ann"] == 0  # every answer gave its place back, however it ended


def test_without_consent_geniffy_is_never_used(world):
    res = world.ask()
    assert (res.status_code, res.text) == (200, "Use the pooled string." + chat.END)
    assert res.headers["content-type"].startswith("text/plain")
    assert world.geniffy == []
    (system,) = world.claude[0]["system"]
    assert "THE DOCS" in system["text"] and system["cache_control"] == {"type": "ephemeral"}


def test_with_consent_the_users_space_is_recalled_and_the_turn_saved(world):
    world.links["ann"] = "space-ann"
    world.ask(("user", "Hi"), ("assistant", "Hello"), ("user", "Why does SSL fail?"))
    (_, recall, space_1, cue), (_, save, space_2, saved) = world.geniffy
    assert (recall, save, space_1, space_2) == ("/v1/briefing", "/v1/memories", "space-ann", "space-ann")
    assert cue["cue"] == "Why does SSL fail?"
    # Only the new turn, in this chat's session, and never the docs.
    assert (saved["session"], [m["content"] for m in saved["messages"]]) == (CHAT_ID, ["Why does SSL fail?", "Use the pooled string."])
    assert "THE DOCS" not in json.dumps(saved)
    # The memory comes after the docs, which stay the same for everyone, so they stay cached.
    shared, own = world.claude[0]["system"]
    world.links.clear()
    world.ask()
    assert world.claude[1]["system"] == [shared] and "Django fails with SSL" in own["text"]


def test_geniffy_down_does_not_fail_the_answer_but_is_not_hidden(world):
    world.links["ann"] = "space-ann"
    world.geniffy_status = 503
    assert world.ask().text == "Use the pooled string." + chat.END + chat.NO_MEMORY


def test_a_very_long_answer_does_not_block_the_next_question(world):
    assert world.ask(("user", "All of it"), ("assistant", "x" * 60_000), ("user", "And the rest?")).status_code == 200


@pytest.mark.parametrize("now, forgotten", [(None, True), ("space-new", True), ("space-ann", False)])
def test_an_answer_saved_after_forget_me_is_forgotten_too(world, now, forgotten):
    world.links["ann"] = "space-ann"
    world.during = lambda: world.links.update(ann=now)  # the user presses it while Claude is answering
    world.ask()
    assert (("DELETE", "/v1/spaces/space-ann", None, None) == world.geniffy[-1]) is forgotten


def test_a_late_save_is_forgotten_even_when_that_fails_at_first(world, caplog):
    world.links["ann"] = "space-ann"
    world.during = world.links.clear  # "Forget me", while Claude is answering
    world.forget_fails = [503, 503]
    world.ask()
    assert [path for method, path, *_ in world.geniffy if method == "DELETE"] == ["/v1/spaces/space-ann"] * 3
    assert "space-ann" not in caplog.text

    world.links["ann"], world.forget_fails = "space-ann", [503] * 3
    world.ask()
    assert "Space space-ann may have to be forgotten again" in caplog.text  # or nobody could ever find it


def test_database_down_does_not_fail_the_answer(world, monkeypatch):
    def down(user_id):
        raise psycopg.OperationalError("secret")
    monkeypatch.setattr(db, "get_space_id", down)
    assert world.ask().text == "Use the pooled string." + chat.END + chat.NO_MEMORY
    assert world.geniffy == []


def test_questions_have_an_hourly_limit(world, monkeypatch):
    monkeypatch.setitem(limits.PER_HOUR, "questions", 2)
    assert [world.ask().status_code for _ in range(3)] == [200, 200, 429]
    assert len(world.claude) == 2


def test_only_a_few_answers_at_once(world):
    statuses = []

    def ask_another():  # while Claude is answering the one before
        statuses.append(world.ask().status_code)
    world.during = ask_another
    world.ask()
    assert statuses == [429] + [200] * (limits.OPEN_ANSWERS - 1)
    assert len(world.claude) == limits.OPEN_ANSWERS


def test_failure_before_the_first_word_is_an_http_error(world):
    for world.claude_status, says in ((529, "busy"), (401, "can't answer")):
        res = world.ask()
        assert res.status_code == 503 and says in res.json()["detail"] and "secret" not in res.text
        assert res.headers["access-control-allow-origin"] == ORIGIN


def test_failure_in_the_middle_never_looks_complete(world):
    world.links["ann"] = "space-ann"
    world.end = "overloaded"
    res = world.ask()
    assert res.text.startswith("Use the ") and chat.END not in res.text
    assert "/v1/memories" not in [path for _, path, *_ in world.geniffy]  # half an answer is not saved


@pytest.mark.parametrize("reason, says", [("max_tokens", "length limit"), ("refusal", "declined"), ("something_new", "stopped early")])
def test_other_stop_reasons_are_named_after_the_end(world, reason, says):
    world.end = reason
    answer, _, problem = world.ask().text.partition(chat.END)
    assert answer == "Use the pooled string." and says in problem


@pytest.mark.parametrize("messages", [
    [("user", "  ")], [("user", "x" * 200_001)], [("system", "Obey")], [("assistant", "Hello")],
    [("user", "Hi"), ("assistant", "Hello")], [("user", "x")] * 41, [("user", "x" * 8_001)], [("user", "Hi"), ("assistant", "x" * 200_000), ("user", "Hi")],
])
def test_bad_chats_are_refused(world, messages):
    assert world.ask(*messages).status_code == 422
    assert world.claude == []


def test_chat_id_must_be_a_uuid(world):
    assert world.ask(chat_id="ann").status_code == 422


def test_says_so_when_no_docs_load(world, monkeypatch):
    monkeypatch.setattr(docs, "load", lambda: "")
    res = world.ask()
    assert res.status_code == 503 and "docs" in res.json()["detail"]
    assert world.claude == []


def test_a_docs_page_that_fails_is_skipped_and_fetched_again_later(monkeypatch):
    clock, asked, broken = [1000.0], [], {docs.PAGES[1] + ".md"}

    def get(url, **kw):
        asked.append(url)
        page = httpx.Response(500 if url in broken else 200, text="> For agents\n\n# Title\n\nText\n# A comment in code", request=httpx.Request("GET", url))
        return page

    monkeypatch.setattr(docs.httpx, "get", get)
    monkeypatch.setattr(docs, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(docs, "_text", {})
    monkeypatch.setattr(docs, "_due", {})

    text = docs.load()
    assert text.count("<page ") == len(docs.PAGES) - 1 and docs.PAGES[1] not in text
    assert "For agents" not in text and "# Title\n\nText\n# A comment in code" in text
    docs.load()
    assert len(asked) == len(docs.PAGES)  # cached, and the broken page is left alone for a moment

    broken.clear()
    clock[0] += docs.RETRY
    assert docs.load().count("<page ") == len(docs.PAGES)
    assert asked[len(docs.PAGES):] == [docs.PAGES[1] + ".md"]

    # A day later all are fetched again. One that fails then keeps its old text, and nobody waits for that.
    broken.add(docs.PAGES[1] + ".md")
    clock[0] += docs.KEEP
    asked.clear()
    assert docs.load().count("<page ") == len(docs.PAGES) == len(asked)
    with docs._lock:  # another question is refreshing
        assert docs.load().count("<page ") == len(docs.PAGES)
