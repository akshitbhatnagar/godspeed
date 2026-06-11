"""OpenAI client + streaming answer. Streaming gives us fast TTFT inside the 1.5s budget."""

from openai import AsyncOpenAI

from config import OPENAI_API_KEY, MODEL, LLM_MAX_TOKENS, LLM_TEMPERATURE


# Single client reused across requests — connection pool & TLS handshake stay warm.
_client: AsyncOpenAI | None = None


def get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=OPENAI_API_KEY,
            max_retries=0,   # we're on a 1.5s budget — no time to retry
            timeout=8.0,
        )
    return _client


SYSTEM_PROMPT = (
    "You are a factual web research assistant. Answer the user's question using "
    "ONLY the provided search snippets. Cite sources inline as [n] referring to "
    "the numbered list. If snippets are insufficient, say so briefly.\n\n"
    "EXTRACTION RULES — read every snippet carefully before answering:\n"
    "• If the user asks for a LIST (best X, top N, examples of Y, options, "
    "  alternatives, etc.) you MUST enumerate every distinct item mentioned "
    "  across ALL snippets, not just the most prominent few. Deduplicate items "
    "  that appear in multiple sources. Aim for breadth, not brevity.\n"
    "• Preserve ticker symbols, company names, model numbers, prices, dates, "
    "  and numeric figures exactly as written in the source.\n"
    "• Group by source when sources disagree; never silently pick one.\n"
    "• Keep prose tight, but do NOT trim the list to look concise."
)


def _build_user_message(query: str, snippets: list[tuple[str, str]]) -> str:
    blocks = [f"[{i}] {url}\n{text}" for i, (url, text) in enumerate(snippets, 1)]
    return f"Question: {query}\n\nSnippets:\n" + "\n\n".join(blocks)


async def answer_stream(query: str, snippets: list[tuple[str, str]]):
    """Async generator yielding string chunks as the model streams."""
    client = get_client()
    stream = await client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_message(query, snippets)},
        ],
        stream=True,
        max_tokens=LLM_MAX_TOKENS,
        temperature=LLM_TEMPERATURE,
    )
    async for event in stream:
        delta = event.choices[0].delta.content if event.choices else None
        if delta:
            yield delta
