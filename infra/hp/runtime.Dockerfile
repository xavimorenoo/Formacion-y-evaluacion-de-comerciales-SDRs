FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS base
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade libpam0g libpam-modules libpam-modules-bin libpam-runtime \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /workspace/backend

FROM base AS dependencies
COPY --from=ghcr.io/astral-sh/uv:0.12.11@sha256:79c6f4776b851471cc73b7d21d0cc834bb94383c292e83640d27eff512864df7 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

FROM base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=dependencies /workspace/backend/.venv ./.venv
COPY backend/app ./app
COPY backend/alembic.ini ./alembic.ini
COPY backend/migrations ./migrations
COPY infra/hp/operations.py /ops/operations.py
COPY infra/pein-auth-access.sql /ops/pein-auth-access.sql
RUN useradd --create-home --uid 10001 pein
USER pein
ENV PATH="/workspace/backend/.venv/bin:$PATH"
CMD ["python", "-m", "uvicorn", "app.bootstrap.application:create_app", "--factory", \
     "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-proxy-headers", "--no-access-log", \
     "--ws-max-size", "65536", "--ws-max-queue", "8"]
ARG PEIN_BUILD_SHA
LABEL org.opencontainers.image.revision=$PEIN_BUILD_SHA
