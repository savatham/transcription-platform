# syntax=docker/dockerfile:1
FROM python:3.15-slim AS base
# The virtual environment lives outside /app because docker-compose mounts the source over /app.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PATH=/opt/venv/bin:$PATH
WORKDIR /app
# For PDF files, because the fonts that every PDF reader has lack many accented letters.
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Installs exactly what uv.lock lists; --locked fails the build if it is out of date.
FROM base AS deps
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_NO_CACHE=1
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project --no-dev

# FFmpeg from Debian, which also delivers its security updates. Only the worker and the tests need
# it, so the API image stays small.
FROM base AS ffmpeg
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Development / CI tooling image: tests, linters, migrations.
FROM ffmpeg AS dev
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_CACHE=1
COPY --from=deps /bin/uv /bin/uv
COPY --from=deps /opt/venv /opt/venv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY app ./app
CMD ["pytest"]

# Production image: runtime dependencies only, without uv, non-root.
FROM base AS prod
# Safe by default: forgetting this setting must not switch off the production checks.
ENV ENVIRONMENT=production
COPY --from=deps /opt/venv /opt/venv
COPY app ./app
# So a release can apply its own migrations: `alembic upgrade head`.
COPY alembic.ini ./
COPY migrations ./migrations
RUN useradd --system --uid 10001 --no-create-home appuser
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2).status == 200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# The same code as the API, with FFmpeg. Restart it when it exits; it has no web address to check.
FROM ffmpeg AS worker
ENV ENVIRONMENT=production
COPY --from=prod /opt/venv /opt/venv
COPY --from=prod /app /app
RUN useradd --system --uid 10001 --no-create-home appuser
USER appuser
CMD ["python", "-m", "app.workers.main"]
