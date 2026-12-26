# ContextForge backend image — build from the REPOSITORY ROOT:
#   docker build -f backend/Dockerfile -t contextforge-api .
#
# Two stages: `models` pre-downloads the embedding + cross-encoder weights into
# an HF cache that the runtime stage copies, so the API boots offline (pytest
# and the app both run with HF_HUB_OFFLINE=1).

# ---------------------------------------------------------------- stage 1
FROM python:3.13-slim AS models

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/hf-cache

WORKDIR /build

# CPU-only torch first: the default wheel is ~2 GB larger than necessary.
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch

COPY backend/requirements.txt backend/requirements.lock.txt ./backend/
RUN pip install -r backend/requirements.lock.txt

COPY backend/app ./backend/app
COPY scripts ./scripts
COPY data/demo_documents ./data/demo_documents

RUN python scripts/warmup_models.py

# ---------------------------------------------------------------- stage 2
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/hf-cache \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    CONTEXTFORGE_ENV=production \
    CONTEXTFORGE_DATA_DIR=/data \
    CONTEXTFORGE_DATABASE_URL=sqlite:////data/contextforge.db \
    CONTEXTFORGE_RUN_MIGRATIONS=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /usr/sbin/nologin contextforge \
    && mkdir -p /data \
    && chown -R contextforge:contextforge /data

WORKDIR /app/backend

RUN pip install --index-url https://download.pytorch.org/whl/cpu torch

COPY backend/requirements.txt backend/requirements.lock.txt ./
RUN pip install -r requirements.lock.txt

# Layout mirrors the repository so scripts/resolve paths (ROOT/ backend/) work.
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./alembic.ini
COPY scripts /app/scripts
COPY data/demo_documents /app/data/demo_documents
COPY backend/entrypoint.sh /entrypoint.sh

COPY --from=models /opt/hf-cache /opt/hf-cache

RUN chmod +x /entrypoint.sh \
    && chown -R contextforge:contextforge /app /opt/hf-cache

USER contextforge
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

ENTRYPOINT ["/entrypoint.sh"]
