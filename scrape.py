"""
Parallel scraping with Scrapling, capped by a deadline.

Why threads (not processes) by default:
  Scrapling.Fetcher is httpx + lxml under the hood — almost entirely I/O wait.
  Threads give us true parallelism for that I/O without paying the ~300ms
  ProcessPool spawn cost on macOS (which would blow the 1.5s budget cold).
  Flip EXECUTOR_MODE = "process" in config.py if you specifically want CPU
  parallelism (the executor is pluggable).
"""

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, Executor

from scrapling.fetchers import Fetcher

# Silence Scrapling's per-request INFO + the ERROR spam from expected timeouts
# (the deadline is supposed to abandon slow sites — that's not an error for us).
logging.getLogger("scrapling").setLevel(logging.CRITICAL)

from config import (
    SCRAPE_DEADLINE_S,
    PER_REQUEST_TIMEOUT_S,
    PER_PAGE_CHAR_LIMIT,
    SCRAPE_WORKERS,
    EXECUTOR_MODE,
)


# ── shared, warm executor (created once, reused per query) ────────────────
def _build_executor() -> Executor:
    if EXECUTOR_MODE == "process":
        return ProcessPoolExecutor(max_workers=SCRAPE_WORKERS)
    return ThreadPoolExecutor(max_workers=SCRAPE_WORKERS, thread_name_prefix="scrape")


_EXECUTOR: Executor = _build_executor()


def warmup() -> None:
    """Touch every worker so first real query doesn't pay startup cost."""
    list(_EXECUTOR.map(lambda _: None, range(SCRAPE_WORKERS)))


# Tags whose text is almost always navigation / chrome / legal — drop their text.
_NOISE_SCOPES = ("nav", "header", "footer", "aside", "form", "script", "style")

# Tags that carry actual readable content. Critical: include li/td/th/h* so we
# capture lists & tables — that's where "top 10 X" content actually lives.
_CONTENT_CSS = "h1, h2, h3, h4, p, li, td, th, blockquote"


# ── worker: fetch + extract main readable text ────────────────────────────
def _scrape_one(url: str) -> tuple[str, str]:
    try:
        page = Fetcher.get(
            url,
            timeout=PER_REQUEST_TIMEOUT_S,
            stealthy_headers=True,
            follow_redirects=True,
            retries=1,                # Scrapling needs ≥1; deadline still caps total time
            retry_delay=0,
        )

        # Scope to main content if the page marks it — skips menus & sidebars.
        scope = None
        for sel in ("article", "main", '[role="main"]', "[itemprop='articleBody']"):
            hits = page.css(sel)
            if hits:
                scope = hits[0]
                break
        scope = scope or page

        # Pull content tags in document order; drop anything nested under noise.
        # `scope.css(_CONTENT_CSS)` returns nodes in order — good for narrative flow.
        parts: list[str] = []
        for n in scope.css(_CONTENT_CSS):
            # Skip if any ancestor is a noise tag (nav, footer, etc.)
            cur = n
            skip = False
            for _ in range(8):  # walk up at most 8 levels
                cur = getattr(cur, "parent", None)
                if cur is None:
                    break
                tag = getattr(cur, "tag", "") or ""
                if tag.lower() in _NOISE_SCOPES:
                    skip = True
                    break
            if skip:
                continue
            t = (n.text or "").strip()
            if len(t) >= 3:
                parts.append(t)

        text = " ".join(parts)

        # Fallback if the page didn't have semantic content tags worth catching.
        if len(text) < 300:
            try:
                text = page.get_all_text(strip=True) or text
            except Exception:
                pass

        return url, text[:PER_PAGE_CHAR_LIMIT]
    except Exception:
        return url, ""


# ── async fan-out with hard deadline ──────────────────────────────────────
async def scrape_many(urls: list[str]) -> list[tuple[str, str]]:
    """Fan out scrapes; return whatever finishes inside SCRAPE_DEADLINE_S."""
    if not urls:
        return []

    loop = asyncio.get_running_loop()
    futures = [loop.run_in_executor(_EXECUTOR, _scrape_one, u) for u in urls]

    done, pending = await asyncio.wait(futures, timeout=SCRAPE_DEADLINE_S)
    for f in pending:
        f.cancel()  # best-effort — threads can't actually be killed, but we stop awaiting.

    results: list[tuple[str, str]] = []
    for f in done:
        try:
            url, text = f.result()
            if text:
                results.append((url, text))
        except Exception:
            continue
    return results
