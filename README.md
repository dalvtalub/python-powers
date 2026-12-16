# python-powers

Opinionated Python coding rules for [Claude Code](https://claude.com/claude-code), packaged as a plugin: how to write
the code, how to structure a service, and how to ship it with Docker and CI.

Each rule is a skill with the full text and good/bad examples. In a Python project (a `pyproject.toml`,
`requirements.txt`, `uv.lock` or similar marker, or tracked `.py` files) a `SessionStart` hook loads a short index of
all rules into the session, so Claude knows they exist and opens the right skill before writing code in that area.
Other projects get nothing, so a user-scope install costs no context outside Python work.

A `PostToolUse` hook checks every file Claude writes or edits with the linter for its kind:

| File | Tools |
| --- | --- |
| `*.py`, `*.pyi` | ruff, ty, and import-linter (layer contracts) |
| `Dockerfile`, `Containerfile`, `*.dockerfile` | hadolint |
| `*.sh`, `*.bash` | shellcheck |
| `.github/workflows/*.yml` | actionlint |

How it picks and reports:

- It uses the project's own tools: the binary in the project's `.venv` (searched up to the repository root, so a uv
  workspace's shared `.venv` is found), otherwise the tool on `PATH` or through `uvx`, but only when the project
  configures it (`ruff.toml`, `ty.toml` or a `[tool.ruff]` / `[tool.ty]` section in `pyproject.toml`). A project on
  mypy never gets ty findings.
- import-linter runs only when the project has contracts (`.importlinter` or `[tool.importlinter]`) and from the
  project's environment, since it imports the code. A broken contract blocks only when the edited module is the one
  that imports across the boundary.
- hadolint, shellcheck and actionlint need no project config; they run when installed (`.venv` or `PATH`) and are
  skipped silently otherwise.
- Problems in the lines Claude just edited are sent back as blocking feedback, so Claude fixes them in the same turn.
  Problems elsewhere in the file, usually pre-existing ones, arrive as a short non-blocking note with a count, so a
  legacy file does not flood the context on every edit.
- A tool that fails to run (bad config, crash, timeout) is reported in that note instead of passing silently.
- It only reports; it never rewrites the file. It runs through [uv](https://docs.astral.sh/uv/) when uv is on `PATH`
  and falls back to `python3` (3.9 or newer) otherwise.

## Rules

| Skill | In one line |
| --- | --- |
| `python-code-standards` | Simplest correct design, focused functions, typed domain objects, fail clearly. |
| `explicit-signatures` | Name the parameters a function uses; no bare `*`, no `*args` / `**kwargs` for a known shape. |
| `precise-types` | Fix type-checker diagnostics in the code; no blanket ignores, no rule switches, no `Any` placeholders. |
| `no-needless-abstractions` | No pass-through wrappers, no `utils` modules for one-off logic. |
| `avoid-unnecessary-try-except` | Guards, membership checks and `.get()` before `try/except` control flow. |
| `no-circular-imports` | A cycle means misplaced code: move the shared concept down, never hide it behind a local import. |
| `no-comments-unless-requested` | No new comments or docstrings unless asked; no narration, no change notes. |
| `class-method-order` | Callers above callees; entry points above the private helpers they call. |
| `python-testing` | Test behaviour through the public interface; mock only boundaries; one behaviour per test. |
| `python-tooling` | Use the project's tools; uv, ruff, ty, pytest on changed files; never silence a tool. |
| `llm-model-settings-compatibility` | Check that a model family supports each setting before adding an LLM config. |

### Architecture and infrastructure

| Skill | In one line |
| --- | --- |
| `layered-boundaries` | Pure core, frameworks and I/O at the edges, dependencies point inward; import-linter contracts. |
| `dependency-injection` | Pass collaborators in; build them once at the composition root; no module-level clients. |
| `config-at-the-edge` | One typed settings object loaded at startup; values passed down; no `os.getenv` deep inside. |
| `module-structure` | Group by feature, small public API per package, cohesive files. |
| `domain-errors` | Specific domain exceptions, library errors translated in adapters, one mapping at the edge. |
| `async-discipline` | No blocking calls on the loop, `TaskGroup`, timeouts on every outside call, bounded concurrency. |
| `structured-logging` | Constant messages with fields, log once where handled, configure at the entry point, no secrets. |
| `data-access` | Repositories, one transaction per use case, no N+1, bound parameters only. |
| `api-design` | Schemas apart from models, thin handlers, pagination, status codes, no breaking changes. |
| `service-runtime` | Stateless processes, graceful SIGTERM shutdown, liveness vs readiness, bounded retries. |
| `database-migrations` | Generated and reviewed, expand-migrate-contract, short locks, reversible. |
| `dockerfile` | Multi-stage uv build, pinned slim base, non-root, exec-form `CMD`, no secrets, `.dockerignore`. |
| `docker-compose` | Pinned images, health-checked `depends_on`, no secrets, localhost ports, dev overrides apart. |
| `ci-pipeline` | Actions pinned by SHA, minimal `permissions`, same uv commands as locally, no silenced checks. |

A project's own `CLAUDE.md` and rules take precedence over these.

## Install

### For yourself, in every project

```bash
claude plugin marketplace add dalvtalub/python-powers
claude plugin install python-powers@python-powers
```

Or inside Claude Code:

```text
/plugin marketplace add dalvtalub/python-powers
/plugin install python-powers@python-powers
```

This uses the default `user` scope: the plugin is enabled in `~/.claude/settings.json` and applies to every project
you open.

### For a team, in one project

Run this in the root of the project that should use the plugin:

```bash
claude plugin marketplace add dalvtalub/python-powers
claude plugin install python-powers@python-powers --scope project
```

It records the plugin in the project's `.claude/settings.json`. Commit that file; anyone who opens the project in
Claude Code is then asked to install the marketplace and the plugin. You can also write the file by hand:

```json
{
  "extraKnownMarketplaces": {
    "python-powers": {
      "source": { "source": "github", "repo": "dalvtalub/python-powers" }
    }
  },
  "enabledPlugins": {
    "python-powers@python-powers": true
  }
}
```

To enable it only for yourself in one project, use `--scope local` instead; it writes
`.claude/settings.local.json`, which is not committed.

| Scope | Setting written to | Who gets the plugin |
| --- | --- | --- |
| `user` (default) | `~/.claude/settings.json` | you, in every project |
| `project` | `.claude/settings.json` (committed) | everyone working in the project |
| `local` | `.claude/settings.local.json` (not committed) | you, in this project only |

In every scope the plugin files themselves are downloaded to `~/.claude/plugins/cache/`, one folder per version; the
project only holds the setting, never a copy of the plugin.

### Updating

New versions ship when `version` in `.claude-plugin/plugin.json` changes; [CHANGELOG.md](CHANGELOG.md) lists what
each one changed. To pick one up:

```bash
claude plugin marketplace update python-powers
claude plugin update python-powers@python-powers
```

Then restart Claude Code. Or turn on auto-update for the `python-powers` marketplace in `/plugin`, so new versions
are fetched when Claude Code starts.

### Local development

Point the marketplace at the checkout instead:

```bash
claude plugin marketplace add /path/to/python-powers
```

## Layout

```text
.claude-plugin/
  plugin.json          plugin manifest
  marketplace.json     single-plugin marketplace, so the repo installs directly
hooks/
  hooks.json           SessionStart and PostToolUse hooks
  session_start.sh     the SessionStart hook: prints the index in Python projects only
  rules-index.md       the index it prints into the session
  check_edit.py        the PostToolUse hook: ruff, ty, import-linter, hadolint, shellcheck, actionlint
  test_hooks.py        tests for both hooks
skills/<rule>/SKILL.md one skill per rule
scripts/
  check_skills.py      static checks for skills, manifests, index and README
evals/
  run_evals.py         headless claude runs that check skills fire and change the code
  cases.json           eval cases
  RESULTS.md           pass counts and lift from the last full run
  fixture/             small project the evals run in
.github/workflows/
  checks.yml           runs the pre-commit checks and tests on every push and pull request
CHANGELOG.md           what changed in each version
```

## Checks

`scripts/check_skills.py` validates each skill's frontmatter (valid YAML, `name` matching the folder), line and
word budgets, language tags on code fences, and relative links. It also checks that both manifests carry the same
version, that `CHANGELOG.md` has an entry for that version, that the hook's files exist, and that every skill is
listed exactly once in `hooks/rules-index.md` and in the table above. Lines starting with `warning:` are advisory; anything else fails.

```bash
uv run scripts/check_skills.py
```

Skill evals run real `claude -p` sessions with and without the plugin and grade the result; see
[evals/README.md](evals/README.md). `uv run evals/run_evals.py --validate` checks the cases offline.

These checks run as pre-commit hooks, together with ruff and basic whitespace and JSON/YAML checks, and in CI on
every push and pull request:

```bash
uvx pre-commit install
uvx pre-commit run --all-files
```

## Adding a rule

1. Check whether an existing skill already owns the topic; extend it instead of adding a near-duplicate.
2. Otherwise create `skills/<rule-name>/SKILL.md` with `name` and a `description` that says when to use it.
3. Add a one-line entry to `hooks/rules-index.md` and the table above.
4. Bump `version` in `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`, and add a `CHANGELOG.md`
   entry for it.
5. Add at least one case to `evals/cases.json` that expects the skill.
6. Run `uvx pre-commit run --all-files`.

## License

MIT
