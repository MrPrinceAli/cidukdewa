# syntax=docker/dockerfile:1
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
COPY app ./app
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -e "."

EXPOSE 8000
# Honor the platform-injected PORT (Railway/Render/Fly), defaulting to 8000 for Docker Compose.
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
