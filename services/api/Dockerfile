# syntax=docker/dockerfile:1
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
COPY app ./app
# Newer Playwright drivers need libatomic1, which the slim image lacks.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -e ".[inspect]" \
    && python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

# Screenshots for the Verify tab (headless Chromium, guarded per request).
ENV ENABLE_PLAYWRIGHT=1

EXPOSE 8000
# Honor the platform-injected PORT (Railway/Render/Fly), defaulting to 8000 for Docker Compose.
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
