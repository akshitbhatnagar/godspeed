![Godspeed](assets/logo.png)

# Godspeed — Web Search & Scrape API for AI Agents | Self-Hosted Tavily / Exa Alternative

The simplest way to let your AI agent surf the internet. Godspeed bundles **multi-provider web search, parallel content scraping, and streamed LLM answers** into one sub-1.5-second pipeline — ready to drop into LangChain, LlamaIndex, AutoGen, CrewAI, or any custom agent stack. Open-source, self-hosted, and built for production: a real alternative to **Tavily Search API, Exa Search API, and SerpAPI** with no per-query pricing and full control over your data.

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
| Search | `ddgs` + `yahoo` (weighted random, with fallback) in `asyncio.to_thread` | ~1.0–2.5s | HTTP-only, no API keys, no browser. Pluggable in [search.py](search.py). |
| Scrape | `Scrapling.Fetcher` × `ThreadPoolExecutor`, `asyncio.wait(timeout=)` | ≤ 0.8s (hard deadline) | Threads beat processes for I/O on macOS (no ~300ms spawn). Deadline guarantees forward progress even if a site stalls. |
| LLM | `gpt-4o-mini`, `stream=True`, 700 max tokens | TTFT 0.5–0.8s | Streaming gets first token inside the budget; full answer continues. |

### Why threads, not multiprocessing

Scrapling.Fetcher is httpx + lxml — almost entirely I/O wait. `ProcessPoolExecutor` on macOS uses `spawn`, which costs ~300 ms of Python+Scrapling import per worker on first use. Threads give the same parallelism for I/O with no startup cost. The executor is pluggable: set `EXECUTOR_MODE = "process"` in [config.py](config.py) to flip.

## Install & run

```bash
cd /Users/spurge/Desktop/code_projects/web_search_agent
python3.12 -m venv .venv && source .venv/bin/activate   # 3.10+; 3.9 lacks pyobjc wheels
pip install -r requirements.txt

# single query
python agent.py "Who won the latest Formula 1 race?"

# 3-run benchmark (cold + 2 warm)
python benchmark.py "Who won the latest Formula 1 race?"

# web UI
python server.py        # → http://127.0.0.1:8000
```

## Files

- [config.py](config.py) — API key, model, deadlines, worker counts.
- [search.py](search.py) — `ddgs` + `yahoo` providers, weighted dispatch.
- [scrape.py](scrape.py) — Parallel Scrapling with hard deadline.
- [llm.py](llm.py) — Async OpenAI client + streaming generator.
- [agent.py](agent.py) — Orchestrator + CLI entry.
- [server.py](server.py) — FastAPI server + single-page UI (SSE stream).
- [benchmark.py](benchmark.py) — Per-stage timings across N runs.

## Tunables (config.py)

| Setting | Default | Effect |
|---|---|---|
| `SEARCH_PROVIDER` | `"random"` | `"ddgs"` or `"yahoo"` to pin one. |
| `SEARCH_WEIGHTS` | `{ddgs:1, yahoo:1}` | Bias the weighted random pick. |
| `SEARCH_FALLBACK` | `"yahoo"` | Provider tried if the chosen one returns 0 URLs. |
| `NUM_RESULTS` | 5 | Fewer = faster scrape, less context. |
| `SCRAPE_DEADLINE_S` | 0.8 | Hard cap on scrape phase. Lower for tighter budget. |
| `PER_REQUEST_TIMEOUT_S` | 1.2 | Per-page HTTP timeout (must be ≥ deadline). |
| `PER_PAGE_CHAR_LIMIT` | 6000 | Shorter snippets → faster TTFT. |
| `LLM_MAX_TOKENS` | 700 | Caps answer length (TTFT unaffected). |
| `EXECUTOR_MODE` | `"thread"` | `"process"` for CPU parallelism (pays spawn cost cold). |

## Where to squeeze more latency

1. **Cache search**: `(query → urls)` in Redis (~saves 200–400ms when warm).
2. **Start LLM before all pages finish**: send first 2 pages at 400ms while others scrape (~300ms saved, more complexity).
3. **Prompt caching** with `client.responses.create`: ~50–100ms off the system-prompt cost.
4. **`NUM_RESULTS=3`** if precision matters less than speed.
