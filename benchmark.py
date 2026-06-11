"""Run the same query N times and report per-stage timings (cold vs warm)."""

import asyncio
import statistics
import sys

from agent import ask, _warmup


async def bench(query: str, runs: int = 3) -> None:
    await _warmup()
    rows: list[dict] = []
    for i in range(runs):
        print(f"\n── run {i + 1}/{runs} ──")
        _, t = await ask(query, stream_to_stdout=False)
        rows.append(t)
        print(
            f"search={t['search_ms']}ms  scrape={t['scrape_ms']}ms  "
            f"ttft={t.get('ttft_ms', '–')}ms  total={t['total_ms']}ms  "
            f"pages={t['pages_used']}/{t['urls_found']}"
        )

    totals = [r["total_ms"] for r in rows]
    print(
        f"\n📊 total_ms — min={min(totals):.0f}  "
        f"median={statistics.median(totals):.0f}  "
        f"max={max(totals):.0f}"
    )


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Who is the current CEO of OpenAI?"
    asyncio.run(bench(q, runs=3))
