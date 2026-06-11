# Slim runtime image — pure HTTP pipeline, no browser binaries.
# Final image ~180 MB. Fits comfortably in a 256 MB container.

FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# libxml2 + libxslt for lxml (Scrapling parser). No browser, no playwright.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libxml2 libxslt1.1 ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependencies first for layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App code
COPY config.py search.py scrape.py llm.py agent.py server.py benchmark.py ./

# Drop privileges
RUN useradd --create-home --shell /bin/false app && chown -R app:app /app
USER app

EXPOSE 8000

# Single uvicorn worker per container; scale horizontally with replicas.
CMD ["uvicorn", "server:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "1", \
     "--loop", "uvloop", \
     "--log-level", "warning", \
     "--timeout-keep-alive", "30"]
