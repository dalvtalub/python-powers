# python-powers

Opinionated Python coding rules for [Claude Code](https://claude.com/claude-code), packaged as a plugin.

Each rule is a skill with the full text and good/bad examples. A `SessionStart` hook loads a short index of all
rules into every session, so Claude knows they exist and opens the right skill before writing code in that area.

A `PostToolUse` hook checks every Python file Claude writes or edits with ruff and ty and sends the diagnostics
back, so Claude fixes them in the same turn. It uses the project's own tools: the binary in `.venv/bin`, then one on
`PATH`, then `uvx` when the project configures the tool (`ruff.toml`, `ty.toml` or a `[tool.ruff]` / `[tool.ty]`
section in `pyproject.toml`). A tool it cannot find is skipped. The hook only reports; it never rewrites the file.
The hook needs [uv](https://docs.astral.sh/uv/) on `PATH`.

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

A project's own `CLAUDE.md` and rules take precedence over these.

## Install

```bash
claude plugin marketplace add dalvtalub/python-powers
claude plugin install python-powers@python-powers
```

Or inside Claude Code:

```text
/plugin marketplace add dalvtalub/python-powers
/plugin install python-powers@python-powers
```

For local development, point the marketplace at the checkout instead:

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
  rules-index.md       the index the SessionStart hook prints into the session
  check_python.py      the PostToolUse hook: ruff and ty on the edited file
  test_check_python.py tests for the hook
skills/<rule>/SKILL.md one skill per rule
scripts/
  check_skills.py      static checks for skills, manifests, index and README
evals/
  run_evals.py         headless claude runs that check skills fire and change the code
  cases.json           eval cases
  fixture/             small project the evals run in
```

## Checks

`scripts/check_skills.py` validates each skill's frontmatter (valid YAML, `name` matching the folder), line and
word budgets, language tags on code fences, and relative links. It also checks that both manifests carry the same
version, that the hook's files exist, and that every skill is listed exactly once in `hooks/rules-index.md` and in
the table above. Lines starting with `warning:` are advisory; anything else fails.

```bash
uv run scripts/check_skills.py
```

Skill evals run real `claude -p` sessions with and without the plugin and grade the result; see
[evals/README.md](evals/README.md). `uv run evals/run_evals.py --validate` checks the cases offline.

These checks run as pre-commit hooks, together with ruff and basic whitespace and JSON/YAML checks:

```bash
uvx pre-commit install
uvx pre-commit run --all-files
```

## Adding a rule

1. Check whether an existing skill already owns the topic; extend it instead of adding a near-duplicate.
2. Otherwise create `skills/<rule-name>/SKILL.md` with `name` and a `description` that says when to use it.
3. Add a one-line entry to `hooks/rules-index.md` and the table above.
4. Bump `version` in `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`.
5. Add at least one case to `evals/cases.json` that expects the skill.
6. Run `uvx pre-commit run --all-files`.

## License

MIT
