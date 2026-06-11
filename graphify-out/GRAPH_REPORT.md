# Graph Report - .  (2026-05-29)

## Corpus Check
- Corpus is ~3,362 words - fits in a single context window. You may not need a graph.

## Summary
- 76 nodes · 134 edges · 7 communities (6 shown, 1 thin omitted)
- Extraction: 84% EXTRACTED · 16% INFERRED · 0% AMBIGUOUS · INFERRED: 21 edges (avg confidence: 0.92)
- Token cost: 47,000 input · 2,800 output

## Community Hubs (Navigation)
- [[_COMMUNITY_Search Providers|Search Providers]]
- [[_COMMUNITY_Latency Design & Benchmark|Latency Design & Benchmark]]
- [[_COMMUNITY_HTTPSSE Server|HTTP/SSE Server]]
- [[_COMMUNITY_Parallel Scraping|Parallel Scraping]]
- [[_COMMUNITY_LLM Streaming|LLM Streaming]]
- [[_COMMUNITY_Warm-up & CLI Entry|Warm-up & CLI Entry]]
- [[_COMMUNITY_Dependencies|Dependencies]]

## God Nodes (most connected - your core abstractions)
1. `ask()` - 14 edges
2. `answer_stream()` - 10 edges
3. `ask_events()` - 10 edges
4. `_warmup()` - 10 edges
5. `scrape_many()` - 10 edges
6. `google_search()` - 9 edges
7. `bench()` - 7 edges
8. `str` - 7 edges
9. `Web Search Agent README` - 7 edges
10. `get_client()` - 6 edges

## Surprising Connections (you probably didn't know these)
- `_search_bing()` --semantically_similar_to--> `_scrape_one()`  [INFERRED] [semantically similar]
  search.py → scrape.py
- `requirements.txt (pinned deps)` --conceptually_related_to--> `FastAPI app instance`  [INFERRED]
  requirements.txt → server.py
- `Web Search Agent README` --references--> `Pluggable search provider registry`  [EXTRACTED]
  README.md → search.py
- `_startup()` --calls--> `_warmup()`  [EXTRACTED]
  server.py → agent.py
- `bench()` --references--> `Per-stage timings dict`  [INFERRED]
  benchmark.py → agent.py

## Hyperedges (group relationships)
- **Three-stage search→scrape→LLM pipeline** — web_search_agent_search_google_search, web_search_agent_scrape_scrape_many, web_search_agent_llm_answer_stream, web_search_agent_agent_ask [EXTRACTED 1.00]
- **Warm-start strategy (executor + OpenAI client)** — web_search_agent_agent_warmup, web_search_agent_scrape_warmup, web_search_agent_llm_get_client, web_search_agent_server_startup [EXTRACTED 1.00]
- **SSE event flow (server → ask_events → UI)** — web_search_agent_server_event_source, web_search_agent_agent_ask_events, web_search_agent_server_index_html, web_search_agent_concept_sse_event_protocol [EXTRACTED 1.00]

## Communities (7 total, 1 thin omitted)

### Community 0 - "Search Providers"
Cohesion: 0.27
Nodes (15): int, str, _COUNTRY_NAME (ISO to country map), google_search(), _PROVIDERS (provider registry dict), Search → list of result URLs.  Pluggable provider — pick via config.SEARCH_PROVI, Run the configured search provider off the event loop., Bing wraps result URLs as bing.com/ck/a?...&u=a1<base64-url>. Decode it. (+7 more)

### Community 1 - "Latency Design & Benchmark"
Cohesion: 0.20
Nodes (14): int, str, bool, ask(), Run the full pipeline. Returns (final_answer, timings_ms)., bench(), Run the same query N times and report per-stage timings (cold vs warm)., 1.5s end-to-end latency budget (+6 more)

### Community 2 - "HTTP/SSE Server"
Cohesion: 0.19
Nodes (12): str, str, StreamingResponse, ask_events(), Same pipeline as ask() but yields structured events for an SSE/UI client.      E, SSE event protocol (urls/scraped/ttft/token/done), ask(), event_source (SSE async generator) (+4 more)

### Community 3 - "Parallel Scraping"
Cohesion: 0.24
Nodes (10): Executor, str, _build_executor(), _CONTENT_CSS (content tag selector), _EXECUTOR (shared scraping executor), _NOISE_SCOPES (nav/header/footer tags), Parallel scraping with Scrapling, capped by a deadline.  Why threads (not proces, Fan out scrapes; return whatever finishes inside SCRAPE_DEADLINE_S. (+2 more)

### Community 4 - "LLM Streaming"
Cohesion: 0.24
Nodes (10): AsyncOpenAI, str, Snippet tuple list (url, text), answer_stream(), _build_user_message(), _client (cached AsyncOpenAI singleton), get_client(), OpenAI client + streaming answer. Streaming gives us fast TTFT inside the 1.5s b (+2 more)

### Community 5 - "Warm-up & CLI Entry"
Cohesion: 0.36
Nodes (7): _main(), Web search agent — pipeline orchestrator.  Pipeline (target ≤ 1.5s end-to-end):, Pre-warm pools + TLS so the first query doesn't pay startup cost., _warmup(), Pre-warmed pools and TLS, Touch every worker so first real query doesn't pay startup cost., warmup()

## Knowledge Gaps
- **13 isolated node(s):** `StreamingResponse`, `str`, `int`, `AsyncOpenAI`, `bool` (+8 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `google_search()` connect `Search Providers` to `Latency Design & Benchmark`, `HTTP/SSE Server`, `Warm-up & CLI Entry`?**
  _High betweenness centrality (0.276) - this node is a cross-community bridge._
- **Why does `ask()` connect `Latency Design & Benchmark` to `Search Providers`, `HTTP/SSE Server`, `Parallel Scraping`, `LLM Streaming`, `Warm-up & CLI Entry`?**
  _High betweenness centrality (0.232) - this node is a cross-community bridge._
- **Why does `ask_events()` connect `HTTP/SSE Server` to `Search Providers`, `Latency Design & Benchmark`, `Parallel Scraping`, `LLM Streaming`, `Warm-up & CLI Entry`?**
  _High betweenness centrality (0.225) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `ask()` (e.g. with `ask_events()` and `1.5s end-to-end latency budget`) actually correct?**
  _`ask()` has 3 INFERRED edges - model-reasoned connections that need verification._
- **Are the 2 inferred relationships involving `ask_events()` (e.g. with `ask()` and `SSE event protocol (urls/scraped/ttft/token/done)`) actually correct?**
  _`ask_events()` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Are the 2 inferred relationships involving `scrape_many()` (e.g. with `Hard scrape deadline pattern` and `Snippet tuple list (url, text)`) actually correct?**
  _`scrape_many()` has 2 INFERRED edges - model-reasoned connections that need verification._
- **What connects `StreamingResponse`, `Tiny FastAPI server + single-page UI.    $ python server.py        →  http://127`, `str` to the rest of the system?**
  _28 weakly-connected nodes found - possible documentation gaps or missing edges._