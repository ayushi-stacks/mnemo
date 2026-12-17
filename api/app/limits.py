"""How much one user may ask of Claude and Geniffy, which we pay for: one account must not use them up for everyone."""

import math
import time
from collections import Counter, defaultdict, deque
from threading import Lock

from fastapi import HTTPException, status

HOUR = 60 * 60
PER_HOUR = {"questions": 30, "notes": 60}
OPEN_ANSWERS = 3  # at the same time: a second tab, and one that was just stopped

# ponytail: in this process's memory, so a restart clears it and a second instance counts for itself. Neon if that matters.
_used: dict[tuple[str, str], deque[float]] = defaultdict(deque)
_open: Counter[str] = Counter()
_lock = Lock()


def count(user_id: str, what: str) -> None:
    """Counts one of `what`, or refuses it when the user had this hour's share."""
    now = time.monotonic()
    with _lock:
        used = _used[user_id, what]
        while used and used[0] <= now - HOUR:
            used.popleft()
        if len(used) >= PER_HOUR[what]:
            minutes = math.ceil((used[0] + HOUR - now) / 60)
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"That was {PER_HOUR[what]} {what} in an hour, which is the limit. Try again in {minutes} min.",
            )
        used.append(now)


def open_answer(user_id: str) -> None:
    """Takes one of the user's OPEN_ANSWERS. Always give it back with close_answer()."""
    with _lock:
        if _open[user_id] >= OPEN_ANSWERS:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Mnemo is still answering you. Wait for that, or stop it first.")
        _open[user_id] += 1


def close_answer(user_id: str) -> None:
    with _lock:
        _open[user_id] -= 1
