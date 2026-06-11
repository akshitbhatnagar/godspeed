"""
Lightweight search layer — two providers, no browser, no API keys.

  ddgs  : DuckDuckGo via the `ddgs` lib (Bing-backed index, ~1.5–2.5 s)
  yahoo : search.yahoo.com via Scrapling.Fetcher (Bing-backed index, ~1.0 s)

Random 50/50 dispatch. If the picked one returns 0 URLs, fall back to the other.

No browsers, no playwright, no chromium binaries — pure HTTP + lxml. Single
worker fits in ~50 MB RAM, so the whole app deploys on a t4g.nano / 256 MB
container without trouble.
"""

import asyncio
import random
import re
from urllib.parse import quote_plus, unquote, urlsplit

from scrapling.fetchers import Fetcher

from config import (
    NUM_RESULTS,
    SEARCH_LANG,
    SEARCH_REGION,
    SEARCH_PROVIDER,
    SEARCH_WEIGHTS,
    SEARCH_FALLBACK,
)


# Country-name hint used to bias queries when the user hasn't already named one.
_COUNTRY_NAME = {
    "IN": "India", "US": "United States", "UK": "United Kingdom",
    "GB": "United Kingdom", "DE": "Germany", "FR": "France",
    "JP": "Japan", "BR": "Brazil", "AU": "Australia", "CA": "Canada",
}


def _region_biased(query: str) -> str:
    """Append SEARCH_REGION's country name unless it's already in the query.

    Hard-locked to the configured region — does NOT defer to other geographies
    mentioned in the query (e.g. 'US drone stocks' with SEARCH_REGION='IN' still
    appends 'India' so SERP stays India-biased).
    """
    name = _COUNTRY_NAME.get(SEARCH_REGION.upper(), "")
    if not name:
        return query
    if name.lower() in query.lower():
        return query
    return f"{query} {name}"


# ── ddgs (DuckDuckGo) ──────────────────────────────────────────────────────
def _search_ddgs(query: str, n: int) -> list[str]:
    from ddgs import DDGS  # lazy import keeps cold start fast for yahoo-only paths
    region = f"{SEARCH_REGION.lower()}-{SEARCH_LANG}"
    rows = DDGS().text(_region_biased(query), max_results=n,
                       backend="auto", region=region)
    return [r["href"] for r in rows if r.get("href")]


# ── yahoo (search.yahoo.com — static HTML SERP) ────────────────────────────
_YAHOO_RU_RE = re.compile(r"/RU=([^/]+)/")


# Cap per-host results so widget link clusters (e.g. NSE quick-links on stock
# queries) can't crowd out organic results from other domains.
_YAHOO_PER_HOST_CAP = 2


def _search_yahoo(query: str, n: int) -> list[str]:
    # Country subdomains (in.search.yahoo.com, uk.search.yahoo.com) are slow /
    # often unreachable. Use global host + query-text region bias instead.
    url = f"https://search.yahoo.com/search?p={quote_plus(_region_biased(query))}"
    r = Fetcher.get(
        url,
        stealthy_headers=True, follow_redirects=True, retries=1, timeout=3,
        impersonate="chrome120",
    )
    urls: list[str] = []
    seen: set[str] = set()
    per_host: dict[str, int] = {}
    for a in r.css('a[href*="r.search.yahoo.com"]'):
        m = _YAHOO_RU_RE.search(a.attrib.get("href", ""))
        if not m:
            continue
        real = unquote(m.group(1))
        if not (real.startswith("http")
                and "bing.com/aclick" not in real     # paid ad redirect
                and "yahoo.com" not in real            # internal Yahoo links
                and real not in seen):
            continue
        host = urlsplit(real).netloc.lower().removeprefix("www.")
        if per_host.get(host, 0) >= _YAHOO_PER_HOST_CAP:
            continue
        seen.add(real)
        per_host[host] = per_host.get(host, 0) + 1
        urls.append(real)
        if len(urls) >= n:
            break
    return urls


_PROVIDERS = {
    "ddgs":  _search_ddgs,
    "yahoo": _search_yahoo,
}


# ── Random meta-provider with weighted pick + fallback on empty result ─────
def _search_random(query: str, n: int) -> tuple[str, list[str]]:
    names = list(SEARCH_WEIGHTS.keys())
    weights = [SEARCH_WEIGHTS[k] for k in names]
    chosen = random.choices(names, weights=weights, k=1)[0]

    urls: list[str] = []
    fn = _PROVIDERS.get(chosen)
    if fn is not None:
        try:
            urls = fn(query, n)
        except Exception:
            urls = []

    if not urls and SEARCH_FALLBACK and SEARCH_FALLBACK != chosen:
        fb_fn = _PROVIDERS.get(SEARCH_FALLBACK)
        if fb_fn is not None:
            try:
                urls = fb_fn(query, n)
                return f"{SEARCH_FALLBACK} (fallback from {chosen})", urls
            except Exception:
                pass
    return chosen, urls


async def web_search(query: str, num_results: int = NUM_RESULTS) -> tuple[str, list[str]]:
    """Dispatcher across the configured providers.

    Returns (provider_label, urls).
    """
    if SEARCH_PROVIDER == "random":
        return await asyncio.to_thread(_search_random, query, num_results)

    fn = _PROVIDERS.get(SEARCH_PROVIDER)
    if fn is None:
        raise ValueError(
            f"Unknown SEARCH_PROVIDER={SEARCH_PROVIDER!r}. "
            f"Valid: {list(_PROVIDERS) + ['random']}"
        )
    urls = await asyncio.to_thread(fn, query, num_results)
    return SEARCH_PROVIDER, urls
