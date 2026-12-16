---
name: ci-pipeline
description: Use when writing or changing a GitHub Actions workflow, GitLab CI file, or other CI pipeline for a Python project. Pin actions by commit SHA, grant minimal permissions, run the same lint, type-check, and test commands as locally with uv, cache dependencies, and keep secrets out of untrusted runs.
---

# CI Pipeline

CI runs the same checks a developer runs locally, fast, and with as little access as possible. Follow the project's
existing pipeline layout; use this template when there is none.

## Template for GitHub Actions

```yaml
name: checks

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  checks:
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@<full-commit-sha> # v4.2.2
        with:
          persist-credentials: false
      - uses: astral-sh/setup-uv@<full-commit-sha> # v6.4.3
        with:
          enable-cache: true
      - run: uv sync --locked
      - run: uv run ruff check
      - run: uv run ruff format --check
      - run: uv run ty check
      - run: uv run pytest
```

Replace each `<full-commit-sha>` with the 40-character commit of that release; look it up, never guess it.

## Rules

**Supply chain**
- Pin every third-party action to a full commit SHA with the version in a comment. Tags can be moved to malicious
  code. Let Dependabot or Renovate update the pins (`package-ecosystem: github-actions`).
- Pin runner images (`ubuntu-24.04`, not `ubuntu-latest`) and tool versions, so a green build stays green.
- Install dependencies from the lock file only (`uv sync --locked`); CI fails if the lock is out of date.

**Permissions**
- Set `permissions: contents: read` at the top, and grant more per job only where needed (`pull-requests: write`
  for a comment bot, `id-token: write` for OIDC deploys).
- `persist-credentials: false` on checkout unless a later step pushes.
- Deploy with OIDC to the cloud provider, not long-lived keys in secrets.

**Untrusted input**
- Never use `pull_request_target` or `workflow_run` to build or run code from a fork with secrets available.
- Do not interpolate untrusted values (`github.event.pull_request.title`, branch names, issue bodies) directly into
  `run:`. Pass them through `env:` and quote the variable:

```yaml
- env:
    TITLE: ${{ github.event.pull_request.title }}
  run: echo "$TITLE"
```

**Same commands as local**
- CI runs the commands from the README, `Makefile`, or pre-commit config, through `uv run`. Do not invent a second set
  of flags that only CI uses. If the project has pre-commit, `uvx pre-commit run --all-files` is one step.
- Never make a check pass by adding `continue-on-error: true`, `|| true`, or skipping tests. Fix the cause or tell
  the user.

**Speed**
- Cache the uv cache (`enable-cache: true`), not the `.venv`.
- `concurrency` with `cancel-in-progress` for pull requests, `timeout-minutes` on every job.
- Use a matrix only for versions the project actually supports (`requires-python`), and `fail-fast: false` when
  each cell's result matters.
- Services the tests need (Postgres, Redis) run as `services:` with health checks, at the versions production uses.

## Check it

- `actionlint` validates workflow syntax, expressions, and embedded shell. The python-powers hook runs it on edited
  workflow files when actionlint is installed.
- For GitLab CI: `glab ci lint`. Keep the same rules: pinned images, minimal variables exposure, protected secrets
  only on protected branches.
