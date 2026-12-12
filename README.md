# Mnemo

**Docs that remember where you got stuck.**

Mnemo is a docs and onboarding assistant for [Neon](https://neon.com) (serverless Postgres). It answers questions from Neon's docs on connecting an app to Neon, and it remembers each developer across sessions: their stack, what they tried and where they got stuck. Next time, it picks up from there.

Built for the Studio1 Buildathon 2026 (Path 1: one Geniffy space per user).

> Status: **Phase 0 (setup)**. Sign-in, a JWT-verified API route and a Geniffy save/read-back script work. The assistant itself comes in Phases 1-3.

## How it fits together

```
web/  Next.js (App Router)  --Neon Auth session-->  Neon Auth (Better Auth)
  |  Bearer JWT
  v
api/  FastAPI  --verifies JWT via Neon Auth JWKS
  |--> Geniffy (one memory space per user)
  |--> Neon Postgres (user -> Geniffy space link)   [Phase 1]
  '--> Claude (answers)                             [Phase 2]
```

## Where Geniffy is used

| File | What it does |
| --- | --- |
| [api/scripts/geniffy_smoke.py](api/scripts/geniffy_smoke.py) | Phase 0 check: saves a memory, waits for Geniffy to learn it, reads it back with `memories.list` and `briefing`. |

More rows are added as Phases 1-3 land (per-user spaces, recall before each answer, "What do you remember about me?", correct, "Forget me").

## Run it locally

Needs Python 3.12 and Node 20+.

**1. API**

```bash
cd api
python -m venv .venv            # Windows: py -3.12 -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # macOS/Linux: .venv/bin/pip
cp .env.example .env            # then fill in the values
.venv/Scripts/python -m scripts.geniffy_smoke   # saves + reads back one memory
.venv/Scripts/uvicorn app.main:app --reload --port 8000
.venv/Scripts/python -m pytest  # JWT verification tests
```

**2. Web**

```bash
cd web
npm install
cp .env.example .env.local      # then fill in the values
npm run dev                     # http://localhost:3000
```

Create an account, open `/workspace` and click **Call GET /me**. FastAPI should return your Neon Auth user id and email.

## Environment variables

Secrets live only in server-side env files (`api/.env`, `web/.env.local`), which are gitignored. See the `.env.example` files.

| Variable | Where | Secret |
| --- | --- | --- |
| `GENIFFY_API_KEY` | api | yes |
| `DATABASE_URL` | api | yes |
| `NEON_AUTH_BASE_URL` | api, web | no |
| `NEON_AUTH_COOKIE_SECRET` | web (server only) | yes |
| `NEXT_PUBLIC_API_URL` | web | no |

## Neon docs usage

Mnemo links to and briefly quotes Neon's public docs; it does not copy them into this repo. See [docs/neon-docs-terms.md](docs/neon-docs-terms.md).

## Built during the event

All code in this repo was written during the Buildathon online round, starting 12 Dec 2026. Nothing was built beforehand.
