---
name: dockerfile
description: Use when writing or changing a Dockerfile, Containerfile, or .dockerignore for a Python project. Multi-stage build with uv, pinned slim base image, dependency layer before code, non-root user, exec-form CMD, and no secrets in the image.
---

# Dockerfile

Build small, reproducible images that start fast, run as a non-root user, and stop cleanly. Follow the project's
existing Dockerfile conventions; use this template when there is none.

## Template for a uv project

```dockerfile
# syntax=docker/dockerfile:1
FROM python:3.13-slim-bookworm AS builder
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev

COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable


FROM python:3.13-slim-bookworm
RUN groupadd --system app && useradd --system --gid app --no-create-home app
WORKDIR /app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health/live')"]
CMD ["uvicorn", "shop.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

## Rules

**Base image**
- Use an official slim image with an explicit version (`python:3.13-slim-bookworm`), never `latest` or a bare
  `python`. Match the Python version in `pyproject.toml`. Pin by digest (`@sha256:...`) when the project pins.
- Avoid Alpine for Python: musl breaks many wheels and builds get slow.

**Layers and cache**
- Copy and install dependencies (`pyproject.toml`, `uv.lock`) before copying the source, so a code change does not
  reinstall everything.
- Install from the lock file only (`uv sync --locked`, `pip install --require-hashes`). No `pip install` of unpinned
  packages in the image.
- Use cache mounts (`--mount=type=cache`) for package caches instead of leaving them in a layer, or clean up in the
  same `RUN`.
- For system packages: `apt-get update && apt-get install -y --no-install-recommends <pinned packages> && rm -rf
  /var/lib/apt/lists/*` in one `RUN`.

**Multi-stage**
- Compilers, build headers, uv, and dev dependencies stay in the builder stage. The final stage gets only the
  virtualenv and what runs.

**Runtime**
- Run as a non-root user (`USER app`). Files the app does not write are owned by root or read-only.
- Exec form for `CMD`/`ENTRYPOINT` (`["uvicorn", ...]`), so the app is PID 1 and receives SIGTERM. Shell form
  (`CMD uvicorn ...`) wraps it in `sh`, which swallows signals and breaks graceful shutdown (see `service-runtime`).
  If the process spawns children it does not reap, add `--init` at run time or `tini` as entrypoint.
- `PYTHONUNBUFFERED=1` so logs reach stdout immediately.
- One process per container. Migrations run as a separate job or init container, not inside `CMD` before the server.
- `WORKDIR` instead of `cd`; `COPY` instead of `ADD` unless extracting a local archive.

**Secrets**
- Never `COPY` `.env`, keys, or credentials, and never pass secrets with `ARG` or `ENV`: they stay in the image
  history. Use build secrets for private indexes: `RUN --mount=type=secret,id=netrc,target=/root/.netrc uv sync ...`.
- Runtime secrets come from the environment at run time.

## .dockerignore

Every project with a Dockerfile has one, so the build context is small and secrets stay out:

```text
.git
.venv
**/__pycache__
.pytest_cache
.ruff_cache
.mypy_cache
.env
.env.*
!.env.example
tests
docs
*.md
```

Keep files out that the build needs out; add `!README.md` back if the package metadata reads it.

## Check it

- `hadolint Dockerfile` — the python-powers hook runs it after each edit when hadolint is installed. Fix the
  finding; ignore a rule only with an inline `# hadolint ignore=DL3008` and a reason the user agreed to.
- `docker build .` and run the container: it starts as non-root (`docker run --rm <image> id`), the health check
  passes, and `docker stop` exits within a second or two, not after the 10-second kill timeout.
