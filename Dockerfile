FROM python:3.14-slim AS base

RUN apt-get update -qy \
    && apt-get install -qyy \
    -o APT::Install-Recommends=false \
    -o APT::Install-Suggests=false \
    build-essential \
    ca-certificates

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON=python3.14.0 \
    UV_PROJECT_ENVIRONMENT=/pytia

COPY pyproject.toml /_lock/
COPY uv.lock /_lock/

RUN cd /_lock && uv sync --locked --no-install-project
##########################################################################
FROM python:3.14-slim

ENV PATH=/pytia/bin:$PATH

RUN groupadd -r pytia
RUN useradd -r -d /pytia -g pytia -N pytia

COPY --from=base --chown=pytia:pytia /pytia /pytia

USER pytia
WORKDIR /pytia
COPY /app/ app/
