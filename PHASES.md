# Mnemo build phases

Deadline: submit by **19 Dec 2026** (Studio1 Buildathon 2026). Update the checkboxes as phases land.

| Phase | Dates | Goal | Done when |
|---|---|---|---|
| 0. Setup | 12 Dec | Geniffy signup, Neon project, Neon auth with a FastAPI route that reads the signed-in user, check Neon docs terms | One memory saved in Geniffy and read back from a script |
| 1. Memory core | 13-14 Dec | One Geniffy space per signed-in user (link stored in Neon); save stack, attempts and blockers; retrieve at session start | Save, close, return, retrieve and continue works end to end |
| 2. Docs assistant | 15-16 Dec | Chat UI answering from the chosen slice of Neon's docs, with memory feeding the answers | A returning developer gets a clearly better answer than a new one |
| 3. Responsible handling | 17 Dec | "What do you remember about me?", "Forget me", per-user separation, consent note | All three can be shown in the demo |
| 4. Deliverables | 18 Dec | README showing where Geniffy is used, 3-minute video script, feedback form, deployed demo link | Everything below is ready |
| 5. Submit | 19 Dec | Retest from a fresh browser and submit early (buffer day, no new features) | Submitted |

## Checklist

- [x] Phase 0: sign-in, JWT-verified API route, Geniffy save/read-back script
- [x] Phase 1: memory core (run against the real Geniffy and Neon on 17 Dec)
- [x] Phase 2: docs assistant (run against the real Claude, Geniffy and Neon on 17 Dec)
- [x] Phase 3: responsible handling (run against the real Geniffy and Neon on 17 Dec)
- [ ] Phase 4: README, video script, feedback form, deployed frontend and API
- [ ] Phase 5: fresh-browser retest and submission

## Submission requirements

- Submission form: https://forms.gle/zukiuRFkHS3NA7Ga9 (from "Submit your project" on the Buildathon site). The team must be registered.
- Demo must show save, return, retrieve and continue.
- Source code, README showing where Geniffy is used, 3-minute video.
- Developer feedback form: https://forms.gle/mLqomeCAViCzQPEN7
- Keep `GENIFFY_API_KEY` and the Neon connection string server-side only.
- No usage numbers or metrics in the README unless the code supports them.
