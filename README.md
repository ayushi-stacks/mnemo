<p align="center">
  <img src="https://www.buildathon.studio1hq.com/brand-kit/readme-banner.jpg" alt="Buildathon 2026 by Studio1" width="100%" />
</p>

<h1 align="center">Mnemo</h1>

<p align="center"><b>Docs that remember where you got stuck.</b><br />A docs and onboarding assistant for developers who are connecting an app to <a href="https://neon.com">Neon</a> (serverless Postgres).</p>

<p align="center">
  <img src="https://img.shields.io/badge/Buildathon-2026-2f8cff?style=flat-square" alt="Buildathon 2026" />
  <img src="https://img.shields.io/badge/Problem%20statement-PS--06-f26a1b?style=flat-square" alt="Problem statement PS-06" />
  <img src="https://img.shields.io/badge/Memory-Geniffy-17b26a?style=flat-square" alt="Memory by Geniffy" />
</p>

<p align="center">
  <a href="#demo">Demo</a> ·
  <a href="#the-problem">Problem</a> ·
  <a href="#how-geniffy-is-used">Geniffy</a> ·
  <a href="#privacy-and-control">Privacy</a> ·
  <a href="#run-it-locally">Run it</a> ·
  <a href="#team">Team</a>
</p>

---

## Demo

| | |
| --- | --- |
| Video (2:20) | https://youtu.be/J4jA7ZIgBQc |
| Live app | https://mnemo-nine-psi.vercel.app |
| Slides (PDF) | [docs/slides.pdf](docs/slides.pdf) |
| Problem statement | PS-06 · Open innovation ([all statements](https://www.buildathon.studio1hq.com/problem-statements)), Path 1: one Geniffy space per user |

## The problem

A developer who gets stuck connecting an app to a database rarely fixes it in one sitting. The docs, and most assistants on top of them, start from zero each time: the developer explains the stack again, pastes the error again, and gets told to try what already failed.

Mnemo is for developers connecting their first app to Neon. We were two of them while building this.

## What we built

- **Ask Neon's docs.** Answers come from ten pages of Neon's docs about connecting an app, with links to the pages used.
- **Be remembered.** Tell Mnemo your stack, what you tried and where you are stuck. In the next session it offers to continue from there, and the answers fit your stack and skip what already failed.
- **Stay in control.** Memory is off until you turn it on. See what is remembered, correct it, delete it, or press "Forget me".

## How Geniffy is used

| Step | What happens | Code |
| --- | --- | --- |
| Save | Notes are saved with `memories.add`, labelled stack, attempt or blocker. Chats are saved by `wrap()`. | [`add_note`](api/app/memory.py), [`chat`](api/app/chat.py) |
| Return | A new session starts with nothing in the page. The API finds the user's space from their verified sign-in. | [`get_space_id`](api/app/memory.py), [db.py](api/app/db.py) |
| Retrieve | `memories.list` and `sources.list` bring back the stack, attempts and blocker. `wrap()` adds the user's briefing before each answer. | [`session`](api/app/memory.py), [`chat`](api/app/chat.py) |
| Continue | "Continue where you got stuck" asks for the next step, and the answer builds on what is remembered. | [chat.tsx](web/components/chat.tsx), [`MEMORY`](api/app/chat.py) |

- **Spaces:** one per user, with a random id.
- **Data:** saved only with the user's consent, each user's memory kept separate, "Forget me" and corrections supported.

Without Geniffy the key moment is gone: a returning developer is a stranger again.

### In detail

| File | What it does |
| --- | --- |
| [api/app/memory.py](api/app/memory.py) | One space per signed-in user (`client.space(...)`). Saves each note with `memories.add`, labelled `mnemo_kind` = `stack`, `attempt` or `blocker`. At session start it reads `sources.list` (notes Geniffy is still learning, or couldn't) and `memories.list` (what it learned) and groups them by that label. "Continue where you got stuck" shows the newest blocker in the user's own words, with `sources.text`. |
| [api/app/memory.py](api/app/memory.py), "What do you remember about me?" | Pages through `sources.list` and `memories.list` without the label, so it also shows what was learned from chats, each with its source and date. A note that Geniffy merged into another memory is listed too, as it is still saved. |
| [api/app/memory.py](api/app/memory.py), correct and delete | A memory from a chat is corrected with `memories.correct`. One from a note is saved again with `memories.add` under the same label, so it stays in the user's stack, attempts or blockers, and the old one is deleted. Delete is `memories.delete`, plus `sources.delete` for the note or chat once its last memory is deleted, or for one that is not a memory (yet). |
| [api/app/memory.py](api/app/memory.py), "Forget me" | `client.forget_space(...)`, then the link in Neon is deleted, then `forget_space` once more for anything that was being saved at that moment. A note, correction or answer whose save finishes later checks the link itself, and forgets the space again if it is gone. |
| [api/app/chat.py](api/app/chat.py) | With memory on, `client.space(...).wrap(...)` goes around the Claude client: it adds the user's briefing to the prompt before each answer, and saves the question and answer afterwards, as one memory per chat. With memory off, the plain Claude client is used. If Geniffy is down, the answer still comes, with a note that memory is missing. |
| [api/app/db.py](api/app/db.py) | Links a user to their space in Neon (table `memory_spaces`). The space id is random, and the row exists only once the user has turned memory on: without it, Geniffy is never called. |
| [api/app/main.py](api/app/main.py) | Turns Geniffy's errors into short messages for the browser. |
| [api/scripts/geniffy_smoke.py](api/scripts/geniffy_smoke.py) | Phase 0 check: saves a memory, waits for Geniffy to learn it, reads it back with `memories.list` and `briefing`. |

Geniffy learns from a note in the background, so a note you just saved shows as "Learning…" until it becomes a memory.

### Built with Geniffy

Our coding agent, Claude Code, is connected to Geniffy over MCP (`https://api.geniffy.com/mcp`). We connected it on 17 Dec, for the final stage of the build. It saves where the project stands with `remember`, and a new session picks that up with `briefing`:

<img src="docs/geniffy-mcp-tools.png" alt="Geniffy's MCP tools loaded in Claude Code: remember, search memory, briefing and browse memories" width="520" />

<img src="docs/geniffy-mcp.png" alt="Claude Code showing what Geniffy remembers about the Mnemo project" width="520" />

## How it works

![Architecture](docs/architecture.png)

1. The Next.js app signs the developer in with Neon Auth and calls the API with a short-lived signed token.
2. The FastAPI server verifies the token and looks up the user's Geniffy space in Neon. No row means no consent, so Geniffy is not called.
3. Claude answers from Neon's docs. With memory on, Geniffy's briefing about this developer is part of the prompt.
4. The question and answer are saved to the same space for next time.

### Where Claude is used

[api/app/chat.py](api/app/chat.py) streams each answer from Claude Opus 5.5 (`claude-opus-5-5`) with the official Python SDK.

- The prompt holds the ten pages listed in [api/app/docs.py](api/app/docs.py), and Claude is told to answer only from them. They are one cached block, the same for every user. The user's memory comes after it.
- If Claude's safety filters stop a question, another Claude model answers it (the API's `fallbacks` option).
- One user can ask 30 questions and save 60 notes or corrections an hour ([api/app/limits.py](api/app/limits.py)), so one account can't spend everyone's Claude and Geniffy budget.
- An answer that breaks off, runs into the length limit or is declined says so on the page, and can be asked again.

## Privacy and control

- **Consent first.** Memory is off until the user turns it on, on a note that says what is saved, where and what for. Until then nothing is saved or recalled and Geniffy is never called. The chat works without it.
- **What is stored.** Geniffy stores the notes, the chats (questions and answers) and what it learns from them, under a random id. Neon holds the link from the account to that id, with the date of consent. Claude gets the chat, and with memory on also the user's briefing from Geniffy, to write the answer.
- **One space per user.** The user id comes only from the verified JWT, never from the request. Every memory route works inside the caller's own space, so the id of someone else's memory is a 404.
- **"What do you remember about me?"** lists the newest 500 memories, and which of the newest 500 notes and chats are not learned, and says so when there is more. A note whose facts Geniffy merged into another memory is listed next to that memory, and both have to be deleted to forget it (past 500 memories, such a note is not listed). Each can be deleted, and each memory corrected. Deleting the last memory from a note or chat deletes that note or chat too, unless a new message in the chat is still being learned. Not listed, but kept by Geniffy until "Forget me": chats that taught nothing or whose memories were corrected or merged into another one, and the lessons, stories and plans that Geniffy can draw from what is saved.
- **"Forget me"** asks first, because it can't be undone. The page says it is done only after Geniffy has confirmed it. If Geniffy fails, the link stays and the user can try again. Turning memory on again starts a new, empty space.
- **What "Forget me" does not delete:** the sign-in account in Neon Auth, and what was already sent to Claude to write answers. A save that Geniffy didn't confirm in time, and only finishes after "Forget me" is done, could also stay behind.

## Project structure

```
.
├── README.md
├── PHASES.md              # build plan
├── docs/
│   ├── slides.pdf         # the Buildathon presentation template, filled in (slides.pptx to edit)
│   ├── architecture.png
│   ├── geniffy-mcp*.png   # our coding agent connected to Geniffy
│   └── neon-docs-terms.md # what Neon's terms allow, and what we do about it
├── api/                   # FastAPI
│   ├── .env.example
│   ├── app/
│   │   ├── memory.py      # everything about a user's memory: save, recall, correct, forget
│   │   ├── chat.py        # answers, with Geniffy wrapped around Claude
│   │   ├── docs.py        # the pages of Neon's docs that are used
│   │   ├── db.py          # user -> Geniffy space, in Neon
│   │   ├── auth.py        # verifies the Neon Auth token
│   │   └── limits.py      # hourly limits per user
│   ├── scripts/geniffy_smoke.py
│   └── tests/
└── web/                   # Next.js
    ├── .env.example
    ├── app/               # landing, sign-in and workspace pages
    ├── components/        # chat, memory panel, consent and "Forget me"
    └── lib/               # sign-in client and API calls
```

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

### Environment variables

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

## Tech stack

| Layer | Choice |
| --- | --- |
| Frontend | Next.js, React, Tailwind CSS (Vercel) |
| Backend | FastAPI, Python (Render) |
| Database and sign-in | Neon Postgres, Neon Auth |
| AI model | Claude Opus 5.5 |
| Memory | Geniffy |

## Neon docs usage

Mnemo links to and briefly quotes Neon's public docs; it does not copy them into this repo. See [docs/neon-docs-terms.md](docs/neon-docs-terms.md).

## Built during the event

All code in this repo was written during the Buildathon online round, starting 12 Dec 2026. Nothing was built beforehand.

## Team

| Name | GitHub |
| --- | --- |
| Ayushi Mandal | [@ayushi-stacks](https://github.com/ayushi-stacks) |
| Aftab Alam | [@Aftab48](https://github.com/Aftab48) |

---

<p align="center">Built at <a href="https://www.buildathon.studio1hq.com">Buildathon 2026</a> by Studio1 · Memory by <a href="https://geniffy.com">Geniffy</a></p>
