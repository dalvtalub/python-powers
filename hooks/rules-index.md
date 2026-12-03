# python-powers: Python coding rules

These rules apply whenever you write, edit, or review Python code. The project's own `CLAUDE.md` and rules win
where they say something different. Each rule has a skill with the full text and examples: load it before you
write code in that area.

- `python-powers:python-code-standards` — simplest correct design, readable on the first read, focused functions,
  typed domain objects over loose dicts, fail clearly instead of swallowing errors.
- `python-powers:explicit-signatures` — name the parameters a function uses; no bare `*`, no `*args` / `**kwargs`
  for a known call shape.
- `python-powers:precise-types` — fix type-checker diagnostics in the code; no blanket ignores, no rule switches,
  no `Any` placeholders.
- `python-powers:no-needless-abstractions` — no pass-through wrappers, no `utils` modules for one-off logic.
- `python-powers:avoid-unnecessary-try-except` — guards, membership checks, and `.get()` before `try/except`
  control flow.
- `python-powers:no-circular-imports` — a cycle means the code is in the wrong place; move the shared concept down,
  never hide the cycle behind a local import.
- `python-powers:no-comments-unless-requested` — no new comments or docstrings unless asked; no narration, no
  change notes.
- `python-powers:class-method-order` — callers above callees, entry points above the private helpers they call.
- `python-powers:python-testing` — test behaviour through the public interface, mock only what you cannot
  control, one behaviour per test, no logic in tests, never weaken a test to make it pass.
- `python-powers:python-tooling` — use the project's own tools; uv for dependencies, ruff, ty, and pytest on the
  files you changed before calling work done; never silence a tool to get a green run.
- `python-powers:llm-model-settings-compatibility` — check that a model family supports each setting before you
  add or copy an LLM model config.
