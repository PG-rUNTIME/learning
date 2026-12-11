# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV CONTENT_DIR=/app/content \
    MODELS_CONFIG_PATH=/app/config/models.yml \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first so code changes don't invalidate this layer
COPY pyproject.toml ./
RUN mkdir app && touch app/__init__.py \
    && pip install . \
    && rm -rf app

COPY app ./app
COPY config ./config
COPY content ./content
COPY migrations ./migrations
COPY alembic.ini ./
COPY docker/entrypoint.sh /entrypoint.sh
RUN pip install --no-deps . \
    && chmod +x /entrypoint.sh \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/media && chown -R appuser /app/media

USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"

ENTRYPOINT ["/entrypoint.sh"]
CMD ["api"]
