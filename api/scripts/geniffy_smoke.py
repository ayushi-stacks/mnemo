"""Phase 0 check: save one memory in Geniffy, then read it back.

Run from the api/ folder:
    .venv/Scripts/python -m scripts.geniffy_smoke            # Windows
    .venv/bin/python -m scripts.geniffy_smoke                # macOS/Linux
Add --cleanup to delete the test space afterwards (uses forget_space).
"""

import sys

from geniffy import Geniffy

from app.config import get_settings

SPACE = "mnemo-smoke-test"  # a throwaway space, never a real user's


def main() -> int:
    settings = get_settings()
    if not settings.geniffy_api_key:
        print("GENIFFY_API_KEY is missing. Copy api/.env.example to api/.env and fill it in.")
        return 1

    mem = Geniffy(api_key=settings.geniffy_api_key).space(SPACE)

    print(f"1. Saving a memory to space '{SPACE}'...")
    source = mem.memories.add(
        "I'm building a FastAPI app on Neon. My connection failed when I used the pooled connection string.",
        title="Mnemo smoke test",
    )
    print(f"   source id={source.id} status={source.status}")

    print("2. Waiting for Geniffy to learn from it...")
    source = mem.sources.wait(source.id)
    print(f"   status={source.status} facts={source.facts} error={source.error}")

    print("3. Reading memories back:")
    page = mem.memories.list(limit=10)
    for m in page.memories:
        print(f"   [{m.id}] ({m.kind}) {m.text}")
    if not page.memories:
        print("   (none yet)")

    print("4. Briefing for the cue 'Neon connection':")
    print("   " + (mem.briefing(cue="Neon connection").strip() or "(empty)").replace("\n", "\n   "))

    if "--cleanup" in sys.argv:
        print("5. Forgetting the test space...")
        print(f"   {Geniffy(api_key=settings.geniffy_api_key).forget_space(SPACE)}")

    return 0 if page.memories else 2


if __name__ == "__main__":
    sys.exit(main())
