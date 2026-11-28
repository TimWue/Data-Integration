# syntax=docker/dockerfile:1
ARG PYTHON_IMAGE=python:3.13-slim-bookworm
FROM ${PYTHON_IMAGE}

RUN pip install --no-cache-dir uv==0.11.32

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 1) Nur Abhängigkeiten installieren (gut cachebar, ändert sich selten)
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev

# 2) Projekt-Code
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY pipelines ./pipelines
COPY transform ./transform
COPY scripts ./scripts
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

# Nicht als root laufen; dbt schreibt target/ und logs/ nach /app/transform
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/data \
    && chown -R app:app /app/data /app/transform
USER app

ENV PATH="/app/.venv/bin:$PATH" \
    DATAPLATFORM_TRANSFORM_DIR=/app/transform

ENTRYPOINT ["dataplatform"]
CMD ["--help"]
