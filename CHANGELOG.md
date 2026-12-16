# Changelog

## 0.5.0 — 2026-12-16

- Architecture skills: `layered-boundaries`, `dependency-injection`, `config-at-the-edge`, `module-structure`,
  `domain-errors`, `async-discipline`, `structured-logging`, `data-access`, `api-design`, `service-runtime` and
  `database-migrations`.
- Infrastructure skills: `dockerfile`, `docker-compose` and `ci-pipeline`.
- The `PostToolUse` hook (now `hooks/check_edit.py`) also runs import-linter on Python files when the project has
  contracts, hadolint on Dockerfiles, shellcheck on shell scripts and actionlint on GitHub workflows, when installed.
- An eval case per new skill.

## 0.4.0 — 2026-12-08

- The `PostToolUse` hook blocks only on problems in the lines Claude just edited. Problems elsewhere in the file
  arrive as a short non-blocking note with a count, so editing a legacy file no longer floods the context.
- The hook runs a tool from `PATH` or `uvx` only when the project configures it; a project's own `.venv` binary is
  still always used. A project on mypy no longer gets ty findings.
- The hook finds a `.venv` up to the repository root, so uv workspaces and monorepos use their shared environment.
  Windows `.venv\Scripts` binaries are found too.
- A tool that fails to run or times out is reported instead of skipped silently.
- The hook falls back to `python3` (3.9 or newer) when uv is not on `PATH`.
- The `SessionStart` rules index loads only in Python projects.
- Evals: a `neg-` case checks that no skill loads for a docs-only edit, a `lint_clean` check and a hook case grade
  that new code ends ruff-clean, and every run writes a `summary.md` table of pass counts and lift.
- CI runs the pre-commit checks and tests on every push and pull request.

## 0.3.0 — 2026-12-05

- `PostToolUse` hook that runs ruff and ty on every Python file Claude writes or edits.

## 0.2.0 — 2026-12-03

- `python-testing` and `python-tooling` skills.
- Skill evals, ruff config and pre-commit hooks.

## 0.1.0 — 2026-12-02

- First release: the core rules as skills, the `SessionStart` rules index, and the skill checker.
