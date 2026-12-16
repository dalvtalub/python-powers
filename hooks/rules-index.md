# python-powers: Python coding rules

These rules apply whenever you write, edit, or review Python code and the service around it: its structure,
Dockerfiles, compose files, and CI. The project's own `CLAUDE.md` and rules win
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

## Architecture and infrastructure

- `python-powers:layered-boundaries` — the core holds business rules and does no I/O; frameworks, ORMs, and clients
  stay at the edges; dependencies point inward, enforced with import-linter when the project has layers.
- `python-powers:dependency-injection` — pass clients, sessions, clocks, and settings in; build them once at the
  composition root; no module-level clients or singletons.
- `python-powers:config-at-the-edge` — load configuration once into a typed settings object, fail fast, pass values
  down; no `os.getenv` deep in the code, secrets as `SecretStr`.
- `python-powers:module-structure` — group by feature, not by kind; a small public API per package; cohesive files,
  no catch-all modules.
- `python-powers:domain-errors` — specific domain exceptions in the core, library errors translated in adapters,
  one mapping to status codes at the edge.
- `python-powers:async-discipline` — no blocking calls in `async def`, `TaskGroup` over loose tasks, a timeout on
  every outside call, bounded concurrency.
- `python-powers:structured-logging` — constant messages with data in fields, log once where handled, configure at
  the entry point, never log secrets.
- `python-powers:data-access` — queries in repositories, one transaction per use case, no N+1, no SQL built from
  strings.
- `python-powers:api-design` — request/response schemas separate from models, thin handlers, paginated lists,
  correct status codes, no breaking changes for existing clients.
- `python-powers:service-runtime` — stateless processes, graceful shutdown on SIGTERM, liveness vs readiness
  checks, bounded retries with backoff on idempotent calls.
- `python-powers:database-migrations` — generate and review migrations, expand-migrate-contract for breaking
  changes, short locks, reversible steps.
- `python-powers:dockerfile` — multi-stage uv build, pinned slim base, dependencies before code, non-root user,
  exec-form `CMD`, no secrets, a `.dockerignore`.
- `python-powers:docker-compose` — pinned images, `depends_on` with health checks, no secrets in the file,
  localhost-only ports, dev overrides apart from the base.
- `python-powers:ci-pipeline` — actions pinned by SHA, minimal `permissions`, the same uv commands as locally,
  no untrusted input in `run:`, never silence a failing check.
