# Evals

Runnable checks that the skills fire on realistic prompts and change what the agent writes. Each case runs a headless
`claude -p` session in a throwaway copy of [`fixture/`](fixture/), a small order service, and grades what the session
did.

## Arms

- `with` loads this repository as a plugin (`--plugin-dir`), so the `SessionStart` rules index and every skill are
  available. Expected skills, code rules, and command rules are graded.
- `without` loads no plugin and disables the `Skill` tool. Only code and command rules are graded; the result is the
  baseline for the lift.

A case passes when every check of its `with` arm passes. A failing `without` arm is reported as `MISS` and never
fails the run. When the `without` arm scores as high as the `with` arm, the case gets `WARN no lift`: the model
already follows the rule, so the skill is not proven to matter there.

## Run

```bash
uv run evals/run_evals.py --validate                          # offline: check cases.json, no API calls
uv run evals/run_evals.py --only beh-testing-orders           # one case, both of its arms
uv run evals/run_evals.py --prefix trig- --model haiku        # cheap smoke run of trigger cases
uv run evals/run_evals.py --runs 3 --model sonnet             # full suite, three repetitions
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `--only NAME...` | every case | run these cases |
| `--prefix P...` | every case | run cases whose name starts with any of these (`trig-`, `beh-`, `neg-`) |
| `--arms` | `case` | `case` runs each case's own arms; `with` / `without` force one |
| `--runs N` | 1 | repetitions per case and arm |
| `--model NAME` | CLI default | pass it for any run you want to compare with another |
| `--workers N` | 4 | sessions in flight at once |
| `--timeout SEC` | 900 | per session; a timeout is an error, never a pass |
| `--keep-workdirs` | off | keep the throwaway project copies |
| `EVAL_WORK_ROOT` (env) | system temp dir | where the copies are made |

Each run costs real tokens: a full run is 29 cases and 41 sessions. Start with `--model haiku` or `--only`.

Sessions run with `--setting-sources project`, so user-level settings and installed plugins (including an installed
copy of python-powers) stay out of both arms. They are limited to file tools and a short list of `uv` commands; a
denied command still counts as attempted for `must_commands`. The runner refuses a work root that has a `CLAUDE.md` or
`AGENTS.md` above it, because that file would brief both arms.

Results land in `evals/results/<stamp>/` (gitignored): the raw `*.stream.jsonl` transcript, the changed files as
`*.changed.txt`, `all.json`, and `summary.md`, a table of pass counts and lift per case. After a full run worth
keeping, copy `summary.md` to [`RESULTS.md`](RESULTS.md) so the repository records which rules change behaviour. The exit code is 1 when a `with` arm fails or any session errors.

## Case format

Cases live in [`cases.json`](cases.json). Names start with `trig-` (mainly checks routing, `with` arm only), `beh-`
(both arms, checks behaviour) or `neg-` (a task where no python-powers skill should load).

```json
{
  "name": "beh-try-except-status-lookup",
  "arms": ["with", "without"],
  "expect": ["avoid-unnecessary-try-except"],
  "prompt": "Add status_from_text(value) to shop/orders.py ...",
  "files": ["shop/orders.py"],
  "must": ["def status_from_text\\("],
  "must_not": ["except\\s+\\(?\\s*(KeyError|ValueError)"],
  "note": "free text for maintainers; the runner ignores it"
}
```

| Key | Meaning |
| --- | --- |
| `expect` | skills that must fire in the `with` arm (names without the `python-powers:` prefix) |
| `forbid` | skills that must not fire before the first expected skill; `"*"` means any skill not in `expect` |
| `files` | globs; each must match a changed file, and `must` / `must_not` search only matching files. Default `*.py` |
| `must` / `must_not` | regexes (multiline) over the full text of the changed files |
| `forbid_files` | globs no added or changed file may match, such as `shop/utils.py` |
| `must_commands` / `must_not_commands` | regexes over the Bash commands the session attempted |
| `arms` | `["with"]` (default) or `["with", "without"]` |
| `lint_clean` | `true`: the changed `.py` files must pass the fixture's ruff config (runs `uvx ruff`) |
| `max_turns` | turn cap, default 25; a run that hits it is graded on what it did |

`--validate` (also a pre-commit hook) rejects unknown keys, unknown skills, bad regexes, a `must_not` that already
matches the untouched fixture (it could never pass), a `must` that already matches it (it would pass without any
change), and any skill that no case expects.

## Adding a case

Add one for every rule that exists because an agent got it wrong. Write a prompt a developer would actually send,
with bait for the mistake ("keep it flexible" for `**kwargs`), and grade the mistake with `must_not`. If the fixture
lacks the code the prompt needs, extend [`fixture/`](fixture/) and keep it clean of the patterns other cases forbid.

Offline tests for the runner: `uv run --with pytest pytest evals/test_run_evals.py`.
