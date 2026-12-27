FROM node:24-slim AS web
WORKDIR /app/web
COPY web/package*.json ./
RUN npm ci
COPY web ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
COPY --from=web /app/src/songs/static ./src/songs/static
RUN uv sync --locked --no-dev
ENV PATH=/app/.venv/bin:$PATH DATA_DIR=/data COOKIE_SECURE=1 TRUST_PROXY=1
RUN useradd -m app && mkdir /data && chown app /data
USER app
CMD ["sh", "-c", "gunicorn -w 1 --threads 16 --timeout 300 -b 0.0.0.0:${PORT:-5000} songs.app:app"]
