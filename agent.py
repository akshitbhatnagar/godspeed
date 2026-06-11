"""
Web search agent — pipeline orchestrator.

Pipeline (target ≤ 1.5s end-to-end):
  ┌────────────┐   ┌──────────────────┐   ┌────────────────┐
  │ Google     │ → │ Parallel scrape  │ → │ GPT-4o-mini    │
  │ search     │   │ (deadline=0.8s)  │   │ streaming      │
  └────────────┘   └──────────────────┘   └────────────────┘
    ~300–500ms        ~500–800ms             TTFT ~300–500ms

Key tricks:
  1. Hard scrape deadline → guarantees we move on even if a site is slow.
  2. Stream the LLM → user sees first token well inside budget.
  3. Warm thread-pool + warm OpenAI client → first request isn't penalized.
"""

import asyncio
import sys
import time
from typing import AsyncIterator

from search import google_search
from scrape import scrape_many, warmup as warmup_scrape
from llm import answer_stream, get_client
from config import NUM_RESULTS


async def ask(query: str, *, stream_to_stdout: bool = True) -> tuple[str, dict]:
    """Run the full pipeline. Returns (final_answer, timings_ms)."""
    t0 = time.perf_counter()

    # 1. Search
    provider, urls = await google_search(query, num_results=NUM_RESULTS)
    t_search = time.perf_counter()

    # 2. Scrape (deadline-bounded fan-out)
    snippets = await scrape_many(urls)
    t_scrape = time.perf_counter()

    timings = {
        "search_ms":  round((t_search - t0)        * 1000, 1),
        "scrape_ms":  round((t_scrape - t_search)  * 1000, 1),
        "pages_used": len(snippets),
        "urls_found": len(urls),
        "provider":   provider,
    }

    if not snippets:
        timings["total_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        return "No content could be retrieved within the deadline.", timings

    # 3. LLM stream
    chunks: list[str] = []
    ttft_recorded = False
    async for chunk in answer_stream(query, snippets):
        if not ttft_recorded:
            timings["ttft_ms"] = round((time.perf_counter() - t_scrape) * 1000, 1)
            ttft_recorded = True
        chunks.append(chunk)
        if stream_to_stdout:
            print(chunk, end="", flush=True)
    if stream_to_stdout:
        print()

    timings["total_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return "".join(chunks), timings


async def ask_events(query: str) -> AsyncIterator[dict]:
    """Same pipeline as ask() but yields structured events for an SSE/UI client.

    Event shapes:
      {"type": "urls",    "urls": [...], "search_ms": float}
      {"type": "scraped", "used": [...urls], "scrape_ms": float, "pages_used": int}
      {"type": "ttft",    "ttft_ms": float}
      {"type": "token",   "text": str}
      {"type": "done",    "timings": {...}, "error"?: str}
    """
    t0 = time.perf_counter()

    provider, urls = await google_search(query, num_results=NUM_RESULTS)
    t_search = time.perf_counter()
    yield {"type": "urls", "urls": urls,
           "provider": provider,
           "search_ms": round((t_search - t0) * 1000, 1)}

    snippets = await scrape_many(urls)
    t_scrape = time.perf_counter()
    yield {"type": "scraped",
           "used": [u for u, _ in snippets],
           "scrape_ms": round((t_scrape - t_search) * 1000, 1),
           "pages_used": len(snippets)}

    if not snippets:
        yield {"type": "done",
               "timings": {"total_ms": round((time.perf_counter() - t0) * 1000, 1)},
               "error": "no_pages_within_deadline"}
        return

    ttft_recorded = False
    async for chunk in answer_stream(query, snippets):
        if not ttft_recorded:
            yield {"type": "ttft",
                   "ttft_ms": round((time.perf_counter() - t_scrape) * 1000, 1)}
            ttft_recorded = True
        yield {"type": "token", "text": chunk}

    yield {"type": "done",
           "timings": {"total_ms": round((time.perf_counter() - t0) * 1000, 1)}}


async def _warmup() -> None:
    """Pre-warm pools + TLS so the first query doesn't pay startup cost."""
    warmup_scrape()
    # Touch the OpenAI client so its httpx pool exists before the first call.
    get_client()


async def _main() -> None:
    if len(sys.argv) < 2:
        print('Usage: python agent.py "your question here"')
        sys.exit(1)
    query = " ".join(sys.argv[1:])

    await _warmup()

    print(f"❓ {query}\n")
    print("📝 Answer:\n")
    _, t = await ask(query)
    print(
        f"\n⏱  provider={t.get('provider','?')}  search={t['search_ms']}ms"
        f"  scrape={t['scrape_ms']}ms  ttft={t.get('ttft_ms', '–')}ms"
        f"  total={t['total_ms']}ms  pages={t['pages_used']}/{t['urls_found']}"
    )


if __name__ == "__main__":
    asyncio.run(_main())
