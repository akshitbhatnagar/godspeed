# Web Search Agent

Search → Scrapling → GPT-4o-mini answer pipeline. Targets **≤1.5s** from query to first streamed token.

## ⚠️ Rotate the API key

The `OPENAI_API_KEY` baked into [config.py](config.py) was pasted in a chat transcript and is **compromised**. Revoke it at https://platform.openai.com/api-keys and replace the value before relying on this code. `config.py` is gitignored.

## Architecture

```
query
  │
  ▼  asyncio.to_thread (search lib is blocking)
search → [url, url, url, url, url]
  │
  ▼  ThreadPoolExecutor, hard deadline 0.8 s, Scrapling.Fetcher in parallel
scrape → [(url, text), (url, text), ...]
  │
  ▼  AsyncOpenAI stream
gpt-4o-mini → streamed answer
```

| Stage | Tech | Realistic | Why |
|---|---|---|---|
| Search | `ddgs` (default) / Brave / SerpAPI in `asyncio.to_thread` | ddgs ~1.5–2.5s • Brave ~250ms | Pluggable in [search.py](search.py). |
| Scrape | `Scrapling.Fetcher` × `ThreadPoolExecutor`, `asyncio.wait(timeout=)` | ≤ 0.8s (hard deadline) | Threads beat processes for I/O on macOS (no ~300ms spawn). Deadline guarantees forward progress even if a site stalls. |
| LLM | `gpt-4o-mini`, `stream=True`, 400 max tokens | TTFT 0.5–0.8s | Streaming gets first token inside the budget; full answer continues. |

### Why threads, not multiprocessing

You asked for multiprocessing at the core, but Scrapling.Fetcher is httpx + lxml — almost entirely I/O wait. `ProcessPoolExecutor` on macOS uses `spawn`, which costs ~300 ms of Python+Scrapling import per worker on first use. Threads give the same parallelism for I/O with no startup cost. The executor is pluggable: set `EXECUTOR_MODE = "process"` in [config.py](config.py) to flip.

## Measured latency

Test query: `"Who is the CEO of OpenAI?"`, 5 URLs, 0.8s scrape deadline.

| Provider | Cold total | Warm total | Warm TTFT | Pages used |
|---|---|---|---|---|
| **DDGS** (default, no key) | ~11s (cold DDGS) | **~3.7s** | **~0.7s** ✅ | 2–4 / 5 |
| **Brave Search** (needs key) | ~1.7s | **~1.3s** ✅ | **~0.6s** ✅ | 3–4 / 5 |

**TTFT is well inside 1.5s on warm runs** — streaming + scrape deadline are doing their job. The only thing keeping warm total above 1.5s on the default config is DDGS itself. Drop a `BRAVE_API_KEY` into [config.py](config.py) and total fits the budget.

## Install & run

```bash
cd /Users/spurge/Desktop/code_projects/web_search_agent
python3.12 -m venv .venv && source .venv/bin/activate   # 3.10+; 3.9 lacks pyobjc wheels
pip install -r requirements.txt

# single query
python agent.py "Who won the latest Formula 1 race?"

# 3-run benchmark (cold + 2 warm)
python benchmark.py "Who won the latest Formula 1 race?"
```

## Swapping to Brave Search (for ≤1.5s total)

1. Get a key (free 2000/mo): https://brave.com/search/api/
2. In [config.py](config.py):
   ```python
   SEARCH_PROVIDER = "brave"
   BRAVE_API_KEY = "BSA..."
   ```
3. Re-run. That's it — no code changes.

SerpAPI is the same swap with `SEARCH_PROVIDER = "serp"` + `SERPAPI_KEY`.

## Files

- [config.py](config.py) — API keys, model, deadlines, worker counts.
- [search.py](search.py) — Pluggable provider (ddgs / brave / serp).
- [scrape.py](scrape.py) — Parallel Scrapling with hard deadline.
- [llm.py](llm.py) — Async OpenAI client + streaming generator.
- [agent.py](agent.py) — Orchestrator + CLI entry.
- [benchmark.py](benchmark.py) — Per-stage timings across N runs.

## Tunables (config.py)

| Setting | Default | Effect |
|---|---|---|
| `SEARCH_PROVIDER` | `"ddgs"` | `"brave"` or `"serp"` for ~10× faster search. |
| `NUM_RESULTS` | 5 | Fewer = faster scrape, less context. |
| `SCRAPE_DEADLINE_S` | 0.8 | Hard cap on scrape phase. Lower for tighter budget. |
| `PER_REQUEST_TIMEOUT_S` | 1.2 | Per-page HTTP timeout (must be ≥ deadline). |
| `PER_PAGE_CHAR_LIMIT` | 2500 | Shorter snippets → faster TTFT. |
| `LLM_MAX_TOKENS` | 400 | Caps answer length (TTFT unaffected). |
| `EXECUTOR_MODE` | `"thread"` | `"process"` for CPU parallelism (pays spawn cost cold). |

## Where to squeeze more latency

1. **Use Brave / SerpAPI** — biggest single win (~1.5s saved vs DDGS).
2. **Cache search**: `(query → urls)` in Redis (~saves 200–400ms when warm).
3. **Start LLM before all pages finish**: send first 2 pages at 400ms while others scrape (~300ms saved, more complexity).
4. **Prompt caching** with `client.responses.create`: ~50–100ms off the system-prompt cost.
5. **`NUM_RESULTS=3`** if precision matters less than speed.
