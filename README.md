# Mnemo

**Docs that remember where you got stuck.**

Mnemo is a docs and onboarding assistant for [Neon](https://neon.com) (serverless Postgres). It answers questions from Neon's docs on connecting an app to Neon, and it remembers each developer across sessions: their stack, what they tried and where they got stuck. Next time, it picks up from there.

Built for the Studio1 Buildathon 2026 (Path 1: one Geniffy space per user).

> Status: **Phase 3 (responsible handling)**. Sign in and ask about connecting an app to Neon: Claude answers from Neon's docs, with links. Turn on memory, and the answers fit your stack, skip what already failed and continue from where you got stuck, also next time. You can see everything Mnemo remembers, correct it, delete it, or have all of it forgotten.

## How it fits together

```
web/  Next.js (App Router)  --Neon Auth session-->  Neon Auth (Better Auth)
  |  Bearer JWT
  v
api/  FastAPI  --verifies JWT via Neon Auth JWKS
  |--> Geniffy (one memory space per user)
  |--> Neon Postgres (user -> Geniffy space link)
  |--> Neon's docs (.md pages, kept in memory for a day)
  '--> Claude (answers)
```

## Where Geniffy is used

| File | What it does |
| --- | --- |
| [api/app/memory.py](api/app/memory.py) | One space per signed-in user (`client.space(...)`). Saves each note with `memories.add`, labelled `mnemo_kind` = `stack`, `attempt` or `blocker`. At session start it reads `sources.list` (notes Geniffy is still learning, or couldn't) and `memories.list` (what it learned) and groups them by that label. |
| [api/app/memory.py](api/app/memory.py), "What do you remember about me?" | Pages through `sources.list` and `memories.list` without the label, so it also shows what was learned from chats, each with its source and date. |
| [api/app/memory.py](api/app/memory.py), correct and delete | A memory from a chat is corrected with `memories.correct`. One from a note is saved again with `memories.add` under the same label, so it stays in the user's stack, attempts or blockers, and the old one is deleted. Delete is `memories.delete`, plus `sources.delete` for the note or chat once its last memory is deleted, or for one that is not a memory (yet). |
| [api/app/memory.py](api/app/memory.py), "Forget me" | `client.forget_space(...)`, then the link in Neon is deleted, then `forget_space` once more for anything that was being saved at that moment. A note, correction or answer whose save finishes later checks the link itself, and forgets the space again if it is gone. |
| [api/app/chat.py](api/app/chat.py) | With memory on, `client.space(...).wrap(...)` goes around the Claude client: it adds the user's briefing to the prompt before each answer, and saves the question and answer afterwards, as one memory per chat. With memory off, the plain Claude client is used. If Geniffy is down, the answer still comes, with a note that memory is missing. |
| [api/app/db.py](api/app/db.py) | Links a user to their space in Neon (table `memory_spaces`). The space id is random, and the row exists only once the user has turned memory on: without it, Geniffy is never called. |
| [api/app/main.py](api/app/main.py) | Turns Geniffy's errors into short messages for the browser. |
| [api/scripts/geniffy_smoke.py](api/scripts/geniffy_smoke.py) | Phase 0 check: saves a memory, waits for Geniffy to learn it, reads it back with `memories.list` and `briefing`. |

Geniffy learns from a note in the background, so a note you just saved shows as "Learning…" until it becomes a memory.

## Privacy and control

- **Consent first.** Memory is off until the user turns it on, on a note that says what is saved, where and what for. Until then nothing is saved or recalled and Geniffy is never called. The chat works without it.
- **What is stored.** Geniffy stores the notes, the chats (questions and answers) and what it learns from them, under a random id. Neon holds the link from the account to that id, with the date of consent. Claude gets the chat, and with memory on also the user's briefing from Geniffy, to write the answer.
- **One space per user.** The user id comes only from the verified JWT, never from the request. Every memory route works inside the caller's own space, so the id of someone else's memory is a 404.
- **"What do you remember about me?"** lists the newest 500 memories, and which of the newest 500 notes and chats are not learned, and says so when there is more. Each can be deleted, and each memory corrected. Deleting the last memory from a note or chat deletes that note or chat too, unless a new message in the chat is still being learned. Not listed, but kept by Geniffy until "Forget me": chats that taught nothing or whose memories were corrected, and the lessons, stories and plans that Geniffy can draw from what is saved.
- **"Forget me"** asks first, because it can't be undone. The page says it is done only after Geniffy has confirmed it. If Geniffy fails, the link stays and the user can try again. Turning memory on again starts a new, empty space.
- **What "Forget me" does not delete:** the sign-in account in Neon Auth, and what was already sent to Claude to write answers. A save that Geniffy didn't confirm in time, and only finishes after "Forget me" is done, could also stay behind.

## Where Claude is used

[api/app/chat.py](api/app/chat.py) streams each answer from Claude Opus 5.5 (`claude-opus-5-5`) with the official Python SDK.

- The prompt holds the ten pages listed in [api/app/docs.py](api/app/docs.py), and Claude is told to answer only from them. They are one cached block, the same for every user. The user's memory comes after it.
- If Claude's safety filters stop a question, another Claude model answers it (the API's `fallbacks` option).
- One user can ask 30 questions and save 60 notes or corrections an hour ([api/app/limits.py](api/app/limits.py)), so one account can't spend everyone's Claude and Geniffy budget.
- An answer that breaks off, runs into the length limit or is declined says so on the page, and can be asked again.

## Run it locally

Needs Python 3.11 or newer and Node 20.19 or newer.

**1. API**

```bash
cd api
python -m venv .venv            # Windows: py -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # macOS/Linux: .venv/bin/pip
cp .env.example .env            # then fill in the values
.venv/Scripts/python -m scripts.geniffy_smoke   # saves + reads back one memory
.venv/Scripts/uvicorn app.main:app --reload --port 8000
.venv/Scripts/python -m pytest  # no network or keys needed
```

**2. Web**

```bash
cd web
npm install
cp .env.example .env.local      # then fill in the values
npm run dev                     # http://localhost:3000
```

Create an account and ask something on `/workspace`. Then click **Turn on memory** and save a note about your stack, what you tried and where you are stuck. A note shows as "Learning…" and then turns into a memory. Sign out, sign back in, and the page offers to continue from where you got stuck. Ask the same question again to see the difference. **What do you remember about me?** shows, corrects and deletes what is remembered, and **Forget me** deletes all of it.

## Environment variables

Secrets live only in server-side env files (`api/.env`, `web/.env.local`), which are gitignored. See the `.env.example` files.

The API creates its one table in the `DATABASE_URL` database when it starts. Without `DATABASE_URL`, `GENIFFY_API_KEY` or `ANTHROPIC_API_KEY`, sign-in and `GET /me` still work, and a route that needs the missing one answers with a 500 that names it.

| Variable | Where | Secret |
| --- | --- | --- |
| `GENIFFY_API_KEY` | api | yes |
| `ANTHROPIC_API_KEY` | api | yes |
| `DATABASE_URL` | api | yes |
| `NEON_AUTH_BASE_URL` | api, web | no |
| `NEON_AUTH_COOKIE_SECRET` | web (server only) | yes |
| `NEXT_PUBLIC_API_URL` | web | no |

## Neon docs usage

Mnemo links to and briefly quotes Neon's public docs; it does not copy them into this repo. See [docs/neon-docs-terms.md](docs/neon-docs-terms.md).

## Built during the event

All code in this repo was written during the Buildathon online round, starting 12 Dec 2026. Nothing was built beforehand.
