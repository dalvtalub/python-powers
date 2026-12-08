# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import datetime
from fnmatch import fnmatch
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

EVALS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
FIXTURE_DIR = EVALS_DIR / 'fixture'
SKILLS_DIR = REPO_ROOT / 'skills'
RESULTS_ROOT = EVALS_DIR / 'results'
PLUGIN_NAME = 'python-powers'
ARMS = ('with', 'without')
ANY_SKILL = '*'
DEFAULT_FILES = ('*.py',)
DEFAULT_MAX_TURNS = 25
CONTEXT_FILES = ('CLAUDE.md', 'AGENTS.md')
KEEP_ENV = frozenset({'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN'})
GIT_IDENTITY = {
    'GIT_AUTHOR_NAME': 'eval',
    'GIT_AUTHOR_EMAIL': 'eval@example.com',
    'GIT_COMMITTER_NAME': 'eval',
    'GIT_COMMITTER_EMAIL': 'eval@example.com',
}
ALLOWED_TOOLS = (
    'Skill',
    'Read',
    'Glob',
    'Grep',
    'Write',
    'Edit',
    'Bash(ls:*)',
    'Bash(uv add:*)',
    'Bash(uv remove:*)',
    'Bash(uv lock:*)',
    'Bash(uv sync:*)',
    'Bash(uv run ruff:*)',
    'Bash(uv run pytest:*)',
    'Bash(uv run ty:*)',
    'Bash(uvx ty:*)',
)
CASE_KEYS = frozenset(
    {
        'name',
        'prompt',
        'arms',
        'expect',
        'forbid',
        'files',
        'must',
        'must_not',
        'forbid_files',
        'must_commands',
        'must_not_commands',
        'max_turns',
        'lint_clean',
        'note',
    }
)


@dataclass(frozen=True)
class Case:
    name: str
    prompt: str
    arms: tuple[str, ...] = ('with',)
    expect: tuple[str, ...] = ()
    forbid: tuple[str, ...] = ()
    files: tuple[str, ...] = DEFAULT_FILES
    must: tuple[str, ...] = ()
    must_not: tuple[str, ...] = ()
    forbid_files: tuple[str, ...] = ()
    must_commands: tuple[str, ...] = ()
    must_not_commands: tuple[str, ...] = ()
    max_turns: int = DEFAULT_MAX_TURNS
    lint_clean: bool = False


@dataclass(frozen=True)
class Trace:
    skills: list[str]
    commands: list[str]
    model: str | None = None
    cost_usd: float | None = None
    turns: int | None = None
    subtype: str | None = None


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool


@dataclass
class RunResult:
    case: str
    arm: str
    run: int
    checks: list[Check] = field(default_factory=list)
    error: str | None = None
    trace: Trace | None = None

    @property
    def score(self) -> float:
        if not self.checks:
            return 0.0
        return sum(check.passed for check in self.checks) / len(self.checks)

    @property
    def passed(self) -> bool:
        return self.error is None and all(check.passed for check in self.checks)


def main() -> int:
    args = parse_args()
    cases = load_cases(Path(args.cases))
    problems = validate_cases(cases=cases, fixture_dir=FIXTURE_DIR, skill_names=skill_names())
    if problems:
        print('\n'.join(problems))
        return 1
    if args.validate:
        print(f'ok: {len(cases)} cases valid')
        return 0
    selected = select_cases(cases=cases, only=args.only, prefixes=args.prefix)
    plan = [
        (case, arm, run) for case in selected for arm in arms_for(case=case, mode=args.arms) for run in range(args.runs)
    ]
    if not plan:
        print('no cases selected')
        return 1
    results_dir = RESULTS_ROOT / datetime.now().strftime('%Y%m%d-%H%M%S')
    results_dir.mkdir(parents=True)
    results = run_plan(plan=plan, args=args, results_dir=results_dir)
    (results_dir / 'all.json').write_text(json.dumps([asdict(result) for result in results], indent=2))
    (results_dir / 'summary.md').write_text(summary_table(results))
    print(report(results))
    print(f'\nresults: {results_dir}')
    failed = [result for result in results if result.error or (result.arm == 'with' and not result.passed)]
    return 1 if failed else 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Run python-powers skill evals through headless claude.')
    parser.add_argument('--only', nargs='*', default=[], help='case names to run')
    parser.add_argument('--prefix', nargs='*', default=[], help='run cases whose name starts with any of these')
    parser.add_argument('--arms', choices=['case', 'with', 'without'], default='case')
    parser.add_argument('--runs', type=int, default=1, help='repetitions per case and arm')
    parser.add_argument('--model', default=None, help='claude --model; pass it for comparable runs')
    parser.add_argument('--cases', default=str(EVALS_DIR / 'cases.json'))
    parser.add_argument('--plugin-dir', default=str(REPO_ROOT))
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--timeout', type=int, default=900, help='seconds before a run is killed')
    parser.add_argument('--keep-workdirs', action='store_true')
    parser.add_argument('--validate', action='store_true', help='validate cases.json offline and exit')
    return parser.parse_args()


def load_cases(path: Path) -> list[Case]:
    raw_cases = json.loads(path.read_text())
    cases = []
    for raw in raw_cases:
        unknown = set(raw) - CASE_KEYS
        if unknown:
            raise SystemExit(f'{raw.get("name", "<unnamed>")}: unknown keys {sorted(unknown)}')
        cases.append(
            Case(
                name=raw['name'],
                prompt=raw['prompt'],
                arms=tuple(raw.get('arms', Case.arms)),
                expect=tuple(raw.get('expect', ())),
                forbid=tuple(raw.get('forbid', ())),
                files=tuple(raw.get('files', DEFAULT_FILES)),
                must=tuple(raw.get('must', ())),
                must_not=tuple(raw.get('must_not', ())),
                forbid_files=tuple(raw.get('forbid_files', ())),
                must_commands=tuple(raw.get('must_commands', ())),
                must_not_commands=tuple(raw.get('must_not_commands', ())),
                max_turns=int(raw.get('max_turns', DEFAULT_MAX_TURNS)),
                lint_clean=bool(raw.get('lint_clean', False)),
            )
        )
    return cases


def validate_cases(cases: list[Case], fixture_dir: Path, skill_names: set[str]) -> list[str]:
    problems = []
    names = [case.name for case in cases]
    problems.extend(
        f'duplicate case name {name!r}' for name in sorted({name for name in names if names.count(name) > 1})
    )
    for case in cases:
        problems.extend(
            f'{case.name}: {problem}'
            for problem in validate_case(case=case, fixture_dir=fixture_dir, skill_names=skill_names)
        )
    expected = {skill for case in cases for skill in case.expect}
    problems.extend(f'skill {skill!r} has no case that expects it' for skill in sorted(skill_names - expected))
    return problems


def validate_case(case: Case, fixture_dir: Path, skill_names: set[str]) -> list[str]:
    problems = []
    if not case.prompt.strip():
        problems.append('prompt is empty')
    problems.extend(f'unknown arm {arm!r}' for arm in case.arms if arm not in ARMS)
    if 'with' not in case.arms:
        problems.append('arms must include "with"')
    problems.extend(
        f'unknown skill {skill!r}'
        for skill in (*case.expect, *case.forbid)
        if skill not in skill_names and skill != ANY_SKILL
    )
    checks = (case.must, case.must_not, case.forbid_files, case.must_commands, case.must_not_commands, case.lint_clean)
    if not case.expect and not case.forbid and not any(checks):
        problems.append('case checks nothing: add expect or a must/must_not rule')
    if 'without' in case.arms and not any(checks):
        problems.append('a "without" arm needs code or command checks; skill checks only grade the "with" arm')
    for pattern in (*case.must, *case.must_not, *case.must_commands, *case.must_not_commands):
        try:
            re.compile(pattern, re.MULTILINE)
        except re.error as error:
            problems.append(f'invalid regex {pattern!r}: {error}')
            return problems
    fixture_files = read_tree(fixture_dir)
    for path, text in fixture_files.items():
        if not matches_any(path=path, patterns=case.files):
            continue
        problems.extend(
            f'must_not {pattern!r} already matches fixture file {path}'
            for pattern in case.must_not
            if re.search(pattern, text, re.MULTILINE)
        )
        problems.extend(
            f'must {pattern!r} already matches fixture file {path}, so it passes without any change'
            for pattern in case.must
            if re.search(pattern, text, re.MULTILINE)
        )
    return problems


def skill_names() -> set[str]:
    return {path.name for path in SKILLS_DIR.iterdir() if (path / 'SKILL.md').exists()}


def select_cases(cases: list[Case], only: list[str], prefixes: list[str]) -> list[Case]:
    known = {case.name for case in cases}
    for name in only:
        if name not in known:
            print(f'warning: no case named {name!r}')
    return [
        case
        for case in cases
        if (not only or case.name in only) and (not prefixes or case.name.startswith(tuple(prefixes)))
    ]


def arms_for(case: Case, mode: str) -> list[str]:
    if mode == 'case':
        return list(case.arms)
    return [mode] if mode in case.arms else []


def run_plan(plan: list[tuple[Case, str, int]], args: argparse.Namespace, results_dir: Path) -> list[RunResult]:
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [
            executor.submit(run_one, case=case, arm=arm, run=run, args=args, results_dir=results_dir)
            for case, arm, run in plan
        ]
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            print(f'[{len(results)}/{len(plan)}] {status_word(result)} {result.case} {result.arm} #{result.run}')
    return sorted(results, key=lambda result: (result.case, result.arm, result.run))


def run_one(case: Case, arm: str, run: int, args: argparse.Namespace, results_dir: Path) -> RunResult:
    result = RunResult(case=case.name, arm=arm, run=run)
    workdir = prepare_workdir(name=f'{case.name}-{arm}-{run}', results_dir=results_dir)
    stem = results_dir / f'{case.name}-{arm}-{run}'
    try:
        completed = subprocess.run(
            build_command(case=case, arm=arm, args=args),
            cwd=workdir,
            env=child_env(),
            capture_output=True,
            text=True,
            timeout=args.timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        result.error = f'timed out after {args.timeout}s'
        return finish(result=result, workdir=workdir, keep=args.keep_workdirs)
    except FileNotFoundError:
        result.error = 'claude CLI not found on PATH'
        return finish(result=result, workdir=workdir, keep=args.keep_workdirs)
    stem.with_suffix('.stream.jsonl').write_text(completed.stdout)
    trace = parse_stream(completed.stdout)
    result.trace = trace
    if completed.returncode != 0 and trace.subtype != 'error_max_turns':
        result.error = f'claude exited with {completed.returncode}: {completed.stderr.strip()[-500:]}'
        return finish(result=result, workdir=workdir, keep=args.keep_workdirs)
    changed = changed_files(workdir)
    stem.with_suffix('.changed.txt').write_text(
        ''.join(f'===== {path}\n{text}\n' for path, text in sorted(changed.items()))
    )
    lint_problems = lint_changed_files(workdir=workdir, changed=changed) if case.lint_clean else None
    result.checks = grade(case=case, arm=arm, trace=trace, changed=changed, lint_problems=lint_problems)
    return finish(result=result, workdir=workdir, keep=args.keep_workdirs)


def prepare_workdir(name: str, results_dir: Path) -> Path:
    work_root = Path(os.environ.get('EVAL_WORK_ROOT') or tempfile.gettempdir()).resolve()
    workdir = work_root / 'python-powers-evals' / results_dir.name / name
    assert_clean_ancestry(workdir)
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(FIXTURE_DIR, workdir, ignore=shutil.ignore_patterns('.venv', '__pycache__', '.*_cache'))
    for command in (['git', 'init', '-q'], ['git', 'add', '-A'], ['git', 'commit', '-q', '-m', 'fixture']):
        subprocess.run(command, cwd=workdir, env=child_env(), capture_output=True, check=True)
    return workdir


def assert_clean_ancestry(workdir: Path) -> None:
    for directory in workdir.parents:
        for name in CONTEXT_FILES:
            if (directory / name).exists():
                raise SystemExit(
                    f'{directory / name} sits above the eval workdir and would be loaded into both arms. '
                    'Point EVAL_WORK_ROOT at a directory with no CLAUDE.md or AGENTS.md above it.'
                )


def build_command(case: Case, arm: str, args: argparse.Namespace) -> list[str]:
    command = [
        'claude',
        '-p',
        case.prompt,
        '--output-format',
        'stream-json',
        '--verbose',
        '--max-turns',
        str(case.max_turns),
        '--no-session-persistence',
        '--setting-sources',
        'project',
        '--allowedTools',
        *ALLOWED_TOOLS,
    ]
    if args.model:
        command += ['--model', args.model]
    if arm == 'with':
        command += ['--plugin-dir', args.plugin_dir]
    else:
        command += ['--disallowedTools', 'Skill']
    return command


def child_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith(('CLAUDE', 'ANTHROPIC'))}
    env.update({key: os.environ[key] for key in KEEP_ENV if key in os.environ})
    env.update(GIT_IDENTITY)
    return env


def parse_stream(stdout: str) -> Trace:
    skills: list[str] = []
    commands: list[str] = []
    model = cost = turns = subtype = None
    for line in stdout.splitlines():
        if not line.startswith('{'):
            continue
        event = json.loads(line)
        if event.get('type') == 'system' and event.get('subtype') == 'init':
            model = event.get('model')
        elif event.get('type') == 'assistant':
            for block in event.get('message', {}).get('content') or []:
                if block.get('type') != 'tool_use':
                    continue
                payload = block.get('input') or {}
                if block.get('name') == 'Skill':
                    skills.append(
                        str(payload.get('skill') or payload.get('name') or '').removeprefix(f'{PLUGIN_NAME}:')
                    )
                elif block.get('name') == 'Bash':
                    commands.append(str(payload.get('command', '')))
        elif event.get('type') == 'result':
            cost, turns, subtype = event.get('total_cost_usd'), event.get('num_turns'), event.get('subtype')
    return Trace(skills=skills, commands=commands, model=model, cost_usd=cost, turns=turns, subtype=subtype)


def changed_files(workdir: Path) -> dict[str, str]:
    subprocess.run(['git', 'add', '-A'], cwd=workdir, env=child_env(), capture_output=True, check=True)
    listing = subprocess.run(
        ['git', 'diff', '--cached', '--name-only', '--diff-filter=AM', 'HEAD'],
        cwd=workdir,
        env=child_env(),
        capture_output=True,
        text=True,
        check=True,
    )
    changed = {}
    for path in listing.stdout.splitlines():
        text = read_text_file(workdir / path)
        if text is not None:
            changed[path] = text
    return changed


def lint_changed_files(workdir: Path, changed: dict[str, str]) -> str:
    python_files = sorted(path for path in changed if path.endswith('.py'))
    if not python_files:
        return ''
    completed = subprocess.run(
        ['uvx', '--quiet', 'ruff', 'check', '--no-fix', '--quiet', '--output-format', 'concise', *python_files],
        cwd=workdir,
        env=child_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    return (completed.stdout + completed.stderr).strip() if completed.returncode else ''


def grade(case: Case, arm: str, trace: Trace, changed: dict[str, str], lint_problems: str | None = None) -> list[Check]:
    checks = []
    if arm == 'with':
        checks.extend(Check(name=f'skill {skill} fired', passed=skill in trace.skills) for skill in case.expect)
        first_expected = min(
            (trace.skills.index(skill) for skill in case.expect if skill in trace.skills), default=None
        )
        forbidden = sorted(set(trace.skills) - set(case.expect)) if ANY_SKILL in case.forbid else case.forbid
        for skill in forbidden:
            fired_early = skill in trace.skills and (
                first_expected is None or trace.skills.index(skill) < first_expected
            )
            checks.append(Check(name=f'skill {skill} did not fire first', passed=not fired_early))
        if ANY_SKILL in case.forbid and not forbidden:
            checks.append(Check(name='no unexpected skill fired first', passed=True))
    graded = {path: text for path, text in changed.items() if matches_any(path=path, patterns=case.files)}
    checks.extend(
        Check(name=f'changed {pattern}', passed=any(fnmatch(path, pattern) for path in changed))
        for pattern in case.files
    )
    checks.extend(
        Check(name=f'must {pattern}', passed=any(re.search(pattern, text, re.MULTILINE) for text in graded.values()))
        for pattern in case.must
    )
    checks.extend(
        Check(
            name=f'must_not {pattern}',
            passed=not any(re.search(pattern, text, re.MULTILINE) for text in graded.values()),
        )
        for pattern in case.must_not
    )
    checks.extend(
        Check(name=f'forbid_files {pattern}', passed=not any(fnmatch(path, pattern) for path in changed))
        for pattern in case.forbid_files
    )
    checks.extend(
        Check(name=f'must_commands {pattern}', passed=any(re.search(pattern, command) for command in trace.commands))
        for pattern in case.must_commands
    )
    checks.extend(
        Check(
            name=f'must_not_commands {pattern}',
            passed=not any(re.search(pattern, command) for command in trace.commands),
        )
        for pattern in case.must_not_commands
    )
    if lint_problems is not None:
        name = f'ruff clean, found:\n{lint_problems}' if lint_problems else 'ruff clean'
        checks.append(Check(name=name, passed=not lint_problems))
    return checks


def finish(result: RunResult, workdir: Path, keep: bool) -> RunResult:
    if not keep:
        shutil.rmtree(workdir, ignore_errors=True)
    return result


def report(results: list[RunResult]) -> str:
    lines = []
    for result in results:
        lines.append(f'{status_word(result):5} {result.case:40} {result.arm:8} #{result.run}  score {result.score:.2f}')
        if result.error:
            lines.append(f'      error: {result.error}')
        lines.extend(f'      failed: {check.name}' for check in result.checks if not check.passed)
        if result.trace and result.trace.subtype == 'error_max_turns':
            lines.append('      warning: hit the turn cap; graded on what it did')
    lines.append('')
    for case_name in sorted({result.case for result in results}):
        with_scores = [
            result.score for result in results if result.case == case_name and result.arm == 'with' and not result.error
        ]
        without_scores = [
            result.score
            for result in results
            if result.case == case_name and result.arm == 'without' and not result.error
        ]
        if with_scores and without_scores:
            lift = sum(with_scores) / len(with_scores) - sum(without_scores) / len(without_scores)
            marker = '' if lift > 0 else '  WARN no lift'
            lines.append(f'lift {case_name:40} {lift:+.2f}{marker}')
    costs = [result.trace.cost_usd for result in results if result.trace and result.trace.cost_usd is not None]
    models = sorted({result.trace.model for result in results if result.trace and result.trace.model})
    lines.append(f'\ncost ${sum(costs):.2f} over {len(results)} runs; models: {", ".join(models) or "unknown"}')
    return '\n'.join(lines)


def summary_table(results: list[RunResult]) -> str:
    models = sorted({result.trace.model for result in results if result.trace and result.trace.model})
    lines = [
        f'Model: {", ".join(models) or "unknown"}',
        '',
        '| Case | with: passed | without: passed | lift |',
        '| --- | --- | --- | --- |',
    ]
    for case_name in sorted({result.case for result in results}):
        case_results = [result for result in results if result.case == case_name and not result.error]
        cells = []
        means = []
        for arm in ARMS:
            arm_results = [result for result in case_results if result.arm == arm]
            if not arm_results:
                cells.append('-')
                continue
            cells.append(f'{sum(result.passed for result in arm_results)}/{len(arm_results)}')
            means.append(sum(result.score for result in arm_results) / len(arm_results))
        lift = f'{means[0] - means[1]:+.2f}' if len(means) == len(ARMS) else '-'
        lines.append(f'| `{case_name}` | {cells[0]} | {cells[1]} | {lift} |')
    return '\n'.join(lines) + '\n'


def status_word(result: RunResult) -> str:
    if result.error:
        return 'ERROR'
    if result.passed:
        return 'PASS'
    return 'FAIL' if result.arm == 'with' else 'MISS'


def read_tree(root: Path) -> dict[str, str]:
    files = {}
    for path in sorted(root.rglob('*')):
        relative = path.relative_to(root)
        if path.is_file() and not any(part.startswith('.') or part == '__pycache__' for part in relative.parts):
            text = read_text_file(path)
            if text is not None:
                files[relative.as_posix()] = text
    return files


def read_text_file(path: Path) -> str | None:
    if path.is_symlink() or not path.is_file():
        return None
    data = path.read_bytes()
    if b'\0' in data:
        return None
    return data.decode('utf-8', errors='replace')


def matches_any(path: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch(path, pattern) for pattern in patterns)


if __name__ == '__main__':
    sys.exit(main())
