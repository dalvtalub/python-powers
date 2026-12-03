---
name: python-tooling
description: Use when adding, removing, or upgrading a Python dependency, running or configuring the formatter, linter, type checker, or tests, editing `pyproject.toml` or `.pre-commit-config.yaml`, or deciding what to run after a code change.
---

# Python Tooling

Use the tools the project already has, run them the way the project runs them, and check your change with them before
you call it done.

## Find the project's tools first

Look before you run anything: `pyproject.toml`, the lock file, `Makefile`, `.pre-commit-config.yaml`, and CI config
tell you the package manager, linter, type checker, and test command. If the project uses Poetry and mypy, use Poetry
and mypy; do not introduce a second tool for a job that already has one. The defaults below apply when the project
leaves a choice open or is new.

## Default stack

| Job | Tool | Command |
| --- | --- | --- |
| Dependencies and virtualenv | uv | `uv add`, `uv remove`, `uv sync`, `uv run` |
| Lint and import sorting | ruff | `uv run ruff check --fix <paths>` |
| Formatting | ruff | `uv run ruff format <paths>` |
| Type checking | ty (or the project's mypy / pyright) | `uv run ty check` |
| Tests | pytest | `uv run pytest` |
| Git hooks | pre-commit or prek | `uvx pre-commit run --all-files` |

Keep tool configuration in `pyproject.toml` when the tool supports it.

## Dependencies

- Add and remove packages with the package manager: `uv add <package>`, `uv add --group dev <package>`,
  `uv remove <package>`. Never edit the lock file by hand, and never `pip install` into the project environment.
- Do not guess version numbers. Let the resolver pick the latest compatible version; to upgrade on purpose, use
  `uv lock --upgrade-package <package>`.
- Run project commands through the manager (`uv run pytest`, not `pytest`), so the right environment is used whether
  or not a virtualenv is active.
- Add a dependency only when the standard library or an existing dependency does not already cover the need.

## After every change

Run, on the files you changed, before reporting the work as done:

```bash
uv run ruff check --fix <paths>
uv run ruff format <paths>
uv run ty check <paths>
uv run pytest <related tests>
```

Lint before formatting: an autofix can leave code the formatter rewrites. Run the whole suite when the change touches
shared code. If a command cannot run (missing tool, no network), say so in the response instead of implying it passed.

## Do not make the tools quiet

- Fix a lint or type diagnostic in the code (`precise-types`). Do not add rule ignores, per-file ignores, or overrides
  to `pyproject.toml` to get a green run.
- Do not reformat or re-lint the whole project as a side effect of a small change; touch only your files unless the
  task is the cleanup.
- Do not skip hooks (`git commit --no-verify`) or mark failing tests as `skip` / `xfail` to get past a check.
- Do not change tool settings (line length, quote style, enabled rules, Python version) unless the task is about them.

## Examples

```bash
# ❌ BAD — bypasses the lock file and the project environment
pip install httpx==0.27.0

# ✅ GOOD — the resolver picks the version and records it in uv.lock
uv add httpx
```

```toml
# ❌ BAD — silences the finding for the whole module
[tool.ruff.lint.per-file-ignores]
"app/billing.py" = ["B006"]
```

```python
# ✅ GOOD — fix what B006 reported
def add_item(item: str, items: list[str] | None = None) -> list[str]:
    items = [] if items is None else items
    items.append(item)
    return items
```
