# 鳥人間グランプリ: フロントエンドをビルドし、FastAPI から一緒に配信する 1 コンテナ構成
#
#   docker build -t birdman .
#   docker run -p 8000:8000 -v birdman-data:/data -e ANTHROPIC_API_KEY=... birdman
#
# SQLite と投稿画像は /data に保存される。消えないディスク (ボリューム) を必ず割り当てること。

FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm test && npm run build


FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.5.9 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    BIRDMAN_DATA_DIR=/data

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/app ./app
COPY --from=frontend /app/frontend/dist /app/frontend/dist

RUN useradd --create-home --uid 10001 birdman && mkdir -p /data && chown birdman /data
# 起動時に /data の持ち主を直してから、root ではなく birdman で動かす (docker-entrypoint.sh)
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
VOLUME /data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"

# プロキシの後ろに置くときは BIRDMAN_CLIENT_IP_HEADER か FORWARDED_ALLOW_IPS を設定する (README 参照)
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
