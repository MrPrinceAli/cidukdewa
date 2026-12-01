# Playwright-enabled image for the isolated crawler.
FROM mcr.microsoft.com/playwright/python:v1.47.0-jammy

WORKDIR /app

COPY pyproject.toml ./
COPY crawler ./crawler

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -e ".[playwright]"

ENV APP_ENV=production
EXPOSE 8100

CMD ["uvicorn", "crawler.main:app", "--host", "0.0.0.0", "--port", "8100"]
