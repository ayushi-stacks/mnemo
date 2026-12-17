"""The slice of Neon's docs that Mnemo answers from: how to connect an app to Neon.

Pages come from Neon's own .md endpoints and stay in this process's memory, never on disk or in the database
(docs/neon-docs-terms.md says why).
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

import httpx

log = logging.getLogger("uvicorn.error")

# All of them go into every prompt, so each page costs money and time: about 55,000 tokens together.
PAGES = [
    "https://neon.com/docs/connect/choose-connection",
    "https://neon.com/docs/connect/connect-from-any-app",
    "https://neon.com/docs/connect/connection-pooling",
    "https://neon.com/docs/connect/connection-errors",
    "https://neon.com/docs/connect/connection-latency",
    "https://neon.com/docs/connect/connect-securely",
    "https://neon.com/docs/guides/nextjs",
    "https://neon.com/docs/guides/prisma",
    "https://neon.com/docs/guides/python",
    "https://neon.com/docs/guides/sqlalchemy",
]
KEEP = 24 * 60 * 60  # seconds
RETRY = 60  # seconds, so a page that is down doesn't slow every question

_text: dict[str, str] = {}
_due: dict[str, float] = {}  # when to fetch a page (again)
_lock = Lock()  # questions that arrive together share one fetch instead of each starting their own


def _fetch(url: str) -> str | None:
    try:
        res = httpx.get(url + ".md", timeout=10, follow_redirects=True).raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("Neon docs page %s: %s", url, type(exc).__name__)
        return None
    text = "\n" + res.text
    return text[text.find("\n# ") + 1 :]  # from the title on: the lines above it are for coding agents


def load() -> str:
    """The pages as one text, always in the same order so Claude's prompt cache matches. "" if none could be loaded."""
    if _lock.acquire(blocking=len(_text) < len(PAGES)):  # with a copy of every page, don't wait while another question refreshes
        try:
            now = time.monotonic()
            due = [url for url in PAGES if now >= _due.get(url, 0)]
            if due:
                with ThreadPoolExecutor(len(due)) as pool:
                    for url, text in zip(due, pool.map(_fetch, due)):
                        _due[url] = now + (KEEP if text else RETRY)
                        if text:  # otherwise an older copy stays, if there is one
                            _text[url] = text
        finally:
            _lock.release()
    return "\n\n".join(f'<page url="{url}">\n{_text[url]}\n</page>' for url in PAGES if url in _text)
