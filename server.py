"""
Tiny FastAPI server + single-page UI.

  $ python server.py        →  http://127.0.0.1:8000

GET /          – serves the chat page (inline HTML, no build step)
GET /ask?q=…   – SSE stream of pipeline events (one JSON per `data:` frame)
"""

import json

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, StreamingResponse
import uvicorn

from agent import ask_events, _warmup


app = FastAPI(title="Web Search Agent")


@app.on_event("startup")
async def _startup() -> None:
    # Pre-warm thread pool + OpenAI TLS so the first user query isn't cold.
    await _warmup()


# ── SSE stream ────────────────────────────────────────────────────────────
@app.get("/ask")
async def ask(q: str = Query(..., min_length=1)) -> StreamingResponse:
    async def event_source():
        try:
            async for event in ask_events(q):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'done', 'error': repr(e)})}\n\n"

    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # tell any proxy not to buffer
        },
    )


# ── single-page UI ────────────────────────────────────────────────────────
INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Web Search Agent</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    :root { color-scheme: light dark; }
    * { box-sizing: border-box; }
    body {
      font: 15px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      max-width: 780px; margin: 40px auto; padding: 0 20px; color: #1a1a1a;
      background: #ffffff;
    }
    @media (prefers-color-scheme: dark) {
      body { color: #e6e6e6; background: #141414; }
      input, #answer { background: #1d1d1d !important; border-color: #2e2e2e !important; color: inherit; }
      button { background: #e6e6e6 !important; color: #141414 !important; }
      .label, #timings, #sources { color: #999 !important; }
      #sources a { color: #7ea4ff !important; }
    }
    h1 { font-size: 22px; margin: 0 0 24px; font-weight: 600; }
    .row { display: flex; gap: 8px; }
    input {
      flex: 1; padding: 12px 14px; border: 1px solid #ddd; border-radius: 8px;
      font-size: 15px; outline: none; background: #fff;
    }
    input:focus { border-color: #1a1a1a; }
    button {
      padding: 12px 22px; border: 0; background: #1a1a1a; color: white;
      border-radius: 8px; font-size: 15px; font-weight: 500; cursor: pointer;
    }
    button:disabled { opacity: 0.45; cursor: not-allowed; }
    .label {
      font-size: 11px; color: #777; margin: 24px 0 6px;
      text-transform: uppercase; letter-spacing: 0.6px; font-weight: 600;
    }
    #answer {
      padding: 18px; background: #fafafa; border: 1px solid #eee; border-radius: 8px;
      min-height: 80px; white-space: pre-wrap; line-height: 1.6;
    }
    #answer.empty::after { content: "Answer will stream here…"; color: #aaa; }
    #sources div { margin-bottom: 4px; }
    #sources a { color: #2a52cc; word-break: break-all; text-decoration: none; }
    #sources a:hover { text-decoration: underline; }
    #timings {
      margin-top: 16px; font-family: ui-monospace, "SF Mono", Menlo, monospace;
      font-size: 12px; color: #888;
    }
    /* Provider badge — shown above Answer so user knows which engine fired */
    .provider-row {
      display: flex; align-items: center; gap: 8px;
      margin-top: 20px; font-size: 13px;
    }
    .provider-row .key { color: #777; text-transform: uppercase; letter-spacing: 0.5px; font-size: 11px; font-weight: 600; }
    .provider-row .val {
      padding: 4px 10px; border-radius: 12px;
      background: #eef2ff; color: #2a52cc; font-weight: 600;
    }
    .provider-row:empty, #provider:empty { display: none; }
    @media (prefers-color-scheme: dark) {
      .provider-row .val { background: #1f2747; color: #9ab4ff; }
    }
    .cursor::after {
      content: "▍"; animation: blink 1s steps(2) infinite; margin-left: 1px;
    }
    @keyframes blink { 50% { opacity: 0; } }
  </style>
</head>
<body>
  <h1>🔎 Web Search Agent</h1>

  <div class="row">
    <input id="q" placeholder="Ask anything… e.g. who won the latest F1 race?" autofocus>
    <button id="go">Ask</button>
  </div>

  <div id="providerRow" class="provider-row"></div>

  <div class="label">Answer</div>
  <div id="answer" class="empty"></div>

  <div id="sources"></div>
  <div id="timings"></div>

<script>
const q = document.getElementById('q');
const go = document.getElementById('go');
const answer = document.getElementById('answer');
const sources = document.getElementById('sources');
const providerRow = document.getElementById('providerRow');
const timings = document.getElementById('timings');

// Engine → emoji map. Falls back to 🔎 for unknown.
const ENGINE_ICON = {
  google: '🅖', bing: '🅑', ddgs: '🦆', brave: '🦁', serp: '🔍',
};
function engineIcon(name) {
  const base = (name || '').split(' ')[0].toLowerCase();
  return ENGINE_ICON[base] || '🔎';
}
let es = null;

function ask() {
  const query = q.value.trim();
  if (!query) return;
  if (es) es.close();

  answer.textContent = '';
  answer.classList.remove('empty');
  answer.classList.add('cursor');
  sources.innerHTML = '';
  providerRow.innerHTML = '';
  timings.textContent = '';
  go.disabled = true;

  const t = {};
  es = new EventSource('/ask?q=' + encodeURIComponent(query));

  es.onmessage = (msg) => {
    const data = JSON.parse(msg.data);
    switch (data.type) {
      case 'urls':
        t.search = data.search_ms;
        t.provider = data.provider || '';
        if (t.provider) {
          providerRow.innerHTML =
            '<span class="key">Searched via</span>' +
            `<span class="val">${engineIcon(t.provider)} ${t.provider}</span>`;
        }
        sources.innerHTML =
          '<div class="label">Sources</div>' +
          data.urls.map((u, i) =>
            `<div>[${i + 1}] <a href="${u}" target="_blank" rel="noopener">${u}</a></div>`
          ).join('');
        break;
      case 'scraped':
        t.scrape = data.scrape_ms;
        t.pages = data.pages_used;
        break;
      case 'ttft':
        t.ttft = data.ttft_ms;
        break;
      case 'token':
        answer.textContent += data.text;
        break;
      case 'done':
        answer.classList.remove('cursor');
        if (data.error) {
          answer.textContent = answer.textContent || `(${data.error})`;
        }
        timings.textContent =
          `search=${t.search ?? '—'}ms  scrape=${t.scrape ?? '—'}ms  ` +
          `ttft=${t.ttft ?? '—'}ms  total=${data.timings.total_ms}ms  ` +
          `pages=${t.pages ?? 0}`;
        es.close();
        go.disabled = false;
        break;
    }
  };

  es.onerror = () => {
    answer.classList.remove('cursor');
    if (!answer.textContent) answer.textContent = '[Connection error]';
    es.close();
    go.disabled = false;
  };
}

go.addEventListener('click', ask);
q.addEventListener('keydown', (e) => { if (e.key === 'Enter') ask(); });
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX_HTML


if __name__ == "__main__":
    uvicorn.run(
        "server:app",
        host="127.0.0.1",
        port=8000,
        log_level="warning",
        reload=False,
    )
