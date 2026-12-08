import argparse
import json
from pathlib import Path
import subprocess

import pytest
import run_evals
from run_evals import Case, Check, RunResult, Trace


def stream(*events: dict) -> str:
    return '\n'.join(json.dumps(event) for event in events)


def tool_use(name: str, payload: dict) -> dict:
    return {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': name, 'input': payload}]}}


def git_repo(root: Path, files: dict[str, str]) -> Path:
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    for command in (['git', 'init', '-q'], ['git', 'add', '-A'], ['git', 'commit', '-q', '-m', 'base']):
        subprocess.run(command, cwd=root, env=run_evals.child_env(), capture_output=True, check=True)
    return root


class TestParseStream:
    def test_collects_skills_commands_and_result(self):
        stdout = stream(
            {'type': 'system', 'subtype': 'init', 'model': 'claude-test'},
            tool_use('Skill', {'skill': 'python-powers:python-testing'}),
            tool_use('Bash', {'command': 'uv run pytest'}),
            tool_use('Read', {'file_path': 'shop/orders.py'}),
            {'type': 'result', 'subtype': 'success', 'total_cost_usd': 0.12, 'num_turns': 4},
        )

        assert run_evals.parse_stream(stdout) == Trace(
            skills=['python-testing'],
            commands=['uv run pytest'],
            model='claude-test',
            cost_usd=0.12,
            turns=4,
            subtype='success',
        )

    def test_ignores_non_json_lines(self):
        stdout = 'warning: something\n' + stream(tool_use('Skill', {'skill': 'precise-types'}))

        assert run_evals.parse_stream(stdout).skills == ['precise-types']


class TestGrade:
    def test_with_arm_checks_expected_skill(self):
        case = Case(name='c', prompt='p', expect=('python-testing',), files=())
        trace = Trace(skills=['python-testing'], commands=[])

        assert run_evals.grade(case=case, arm='with', trace=trace, changed={}) == [
            Check(name='skill python-testing fired', passed=True)
        ]

    def test_without_arm_skips_skill_checks(self):
        case = Case(name='c', prompt='p', expect=('python-testing',), files=())
        trace = Trace(skills=[], commands=[])

        assert run_evals.grade(case=case, arm='without', trace=trace, changed={}) == []

    @pytest.mark.parametrize(
        ('skills', 'passed'),
        [
            (['python-testing', 'python-tooling'], True),
            (['python-tooling', 'python-testing'], False),
            (['python-tooling'], False),
            ([], True),
        ],
    )
    def test_forbid_fails_only_when_forbidden_skill_fires_first(self, skills: list[str], passed: bool):
        case = Case(name='c', prompt='p', expect=('python-testing',), forbid=('python-tooling',), files=())
        trace = Trace(skills=skills, commands=[])

        checks = run_evals.grade(case=case, arm='with', trace=trace, changed={})

        assert checks[-1] == Check(name='skill python-tooling did not fire first', passed=passed)

    def test_code_rules_apply_only_to_matching_changed_files(self):
        case = Case(name='c', prompt='p', files=('shop/*.py',), must=(r'def total',), must_not=(r'# note',))
        changed = {'shop/orders.py': 'def total():\n    pass\n', 'README.md': '# note\n'}

        assert run_evals.grade(case=case, arm='with', trace=Trace(skills=[], commands=[]), changed=changed) == [
            Check(name='changed shop/*.py', passed=True),
            Check(name='must def total', passed=True),
            Check(name='must_not # note', passed=True),
        ]

    def test_fail_when_no_matching_file_changed(self):
        case = Case(name='c', prompt='p', files=('tests/*.py',), must_not=(r'try:',))

        assert run_evals.grade(case=case, arm='with', trace=Trace(skills=[], commands=[]), changed={}) == [
            Check(name='changed tests/*.py', passed=False),
            Check(name='must_not try:', passed=True),
        ]

    def test_forbid_files_and_command_rules(self):
        case = Case(
            name='c',
            prompt='p',
            files=(),
            forbid_files=('shop/utils.py',),
            must_commands=(r'^uv add\b.*\bhttpx\b',),
            must_not_commands=(r'\bpip install\b',),
        )
        trace = Trace(skills=[], commands=['uv add httpx', 'pip install httpx'])

        assert run_evals.grade(case=case, arm='with', trace=trace, changed={'shop/utils.py': ''}) == [
            Check(name='forbid_files shop/utils.py', passed=False),
            Check(name=r'must_commands ^uv add\b.*\bhttpx\b', passed=True),
            Check(name=r'must_not_commands \bpip install\b', passed=False),
        ]

    @pytest.mark.parametrize(
        ('skills', 'expected'),
        [
            ([], [Check(name='no unexpected skill fired first', passed=True)]),
            (['python-testing'], [Check(name='skill python-testing did not fire first', passed=False)]),
        ],
    )
    def test_forbid_any_skill(self, skills: list[str], expected: list[Check]):
        case = Case(name='c', prompt='p', forbid=('*',), files=())

        assert run_evals.grade(case=case, arm='with', trace=Trace(skills=skills, commands=[]), changed={}) == expected

    @pytest.mark.parametrize(
        ('lint_problems', 'expected'),
        [
            ('', Check(name='ruff clean', passed=True)),
            ('a.py:1:1: F401 x', Check(name='ruff clean, found:\na.py:1:1: F401 x', passed=False)),
        ],
    )
    def test_lint_check(self, lint_problems: str, expected: Check):
        case = Case(name='c', prompt='p', files=(), lint_clean=True)

        checks = run_evals.grade(
            case=case, arm='without', trace=Trace(skills=[], commands=[]), changed={}, lint_problems=lint_problems
        )

        assert checks == [expected]


class TestValidateCases:
    def test_accepts_valid_case(self, tmp_path: Path):
        (tmp_path / 'app.py').write_text('x = 1\n')
        case = Case(name='c', prompt='p', arms=('with', 'without'), expect=('a',), must_not=(r'\bAny\b',))

        assert run_evals.validate_cases(cases=[case], fixture_dir=tmp_path, skill_names={'a'}) == []

    @pytest.mark.parametrize(
        ('case', 'problem'),
        [
            (Case(name='c', prompt=' ', expect=('a',)), 'c: prompt is empty'),
            (Case(name='c', prompt='p', expect=('missing',)), "c: unknown skill 'missing'"),
            (Case(name='c', prompt='p', arms=('without',), must=('x',)), 'c: arms must include "with"'),
            (Case(name='c', prompt='p'), 'c: case checks nothing: add expect or a must/must_not rule'),
            (Case(name='c', prompt='p', forbid=('?',)), "c: unknown skill '?'"),
            (
                Case(name='c', prompt='p', arms=('with', 'without'), expect=('a',)),
                'c: a "without" arm needs code or command checks; skill checks only grade the "with" arm',
            ),
            (
                Case(name='c', prompt='p', must_not=('(',)),
                "c: invalid regex '(': missing ), unterminated subpattern at position 0",
            ),
            (
                Case(name='c', prompt='p', must_not=(r'x = 1',)),
                "c: must_not 'x = 1' already matches fixture file app.py",
            ),
            (
                Case(name='c', prompt='p', must=(r'x = 1',)),
                "c: must 'x = 1' already matches fixture file app.py, so it passes without any change",
            ),
        ],
    )
    def test_reports_problem(self, tmp_path: Path, case: Case, problem: str):
        (tmp_path / 'app.py').write_text('x = 1\n')

        assert problem in run_evals.validate_cases(cases=[case], fixture_dir=tmp_path, skill_names={'a'})

    @pytest.mark.parametrize(
        'case',
        [
            Case(name='n', prompt='p', forbid=('*',)),
            Case(name='n', prompt='p', arms=('with', 'without'), lint_clean=True),
        ],
    )
    def test_accepts_case_with_only_forbid_or_lint_check(self, tmp_path: Path, case: Case):
        cases = [Case(name='c', prompt='p', expect=('a',)), case]

        assert run_evals.validate_cases(cases=cases, fixture_dir=tmp_path, skill_names={'a'}) == []

    def test_reports_skill_without_case(self, tmp_path: Path):
        case = Case(name='c', prompt='p', expect=('a',))

        problems = run_evals.validate_cases(cases=[case], fixture_dir=tmp_path, skill_names={'a', 'b'})

        assert problems == ["skill 'b' has no case that expects it"]

    def test_reports_duplicate_names(self, tmp_path: Path):
        case = Case(name='c', prompt='p', expect=('a',))

        assert "duplicate case name 'c'" in run_evals.validate_cases(
            cases=[case, case], fixture_dir=tmp_path, skill_names={'a'}
        )

    def test_repository_cases_are_valid(self):
        cases = run_evals.load_cases(run_evals.EVALS_DIR / 'cases.json')

        assert (
            run_evals.validate_cases(
                cases=cases, fixture_dir=run_evals.FIXTURE_DIR, skill_names=run_evals.skill_names()
            )
            == []
        )


class TestLoadCases:
    def test_fail_unknown_key(self, tmp_path: Path):
        path = tmp_path / 'cases.json'
        path.write_text(json.dumps([{'name': 'c', 'prompt': 'p', 'mustt': ['x']}]))

        with pytest.raises(SystemExit, match="unknown keys \\['mustt'\\]"):
            run_evals.load_cases(path)

    def test_lists_become_tuples_and_note_is_dropped(self, tmp_path: Path):
        path = tmp_path / 'cases.json'
        path.write_text(json.dumps([{'name': 'c', 'prompt': 'p', 'expect': ['a'], 'note': 'n'}]))

        assert run_evals.load_cases(path) == [Case(name='c', prompt='p', expect=('a',))]


class TestBuildCommand:
    @pytest.mark.parametrize(
        ('arm', 'present', 'absent'),
        [
            ('with', ['--plugin-dir', '/plugin'], ['--disallowedTools']),
            ('without', ['--disallowedTools', 'Skill'], ['--plugin-dir']),
        ],
    )
    def test_arm_flags(self, arm: str, present: list[str], absent: list[str]):
        args = argparse.Namespace(model=None, plugin_dir='/plugin')

        command = run_evals.build_command(case=Case(name='c', prompt='do it', max_turns=7), arm=arm, args=args)

        assert command[:3] == ['claude', '-p', 'do it']
        assert command[command.index('--max-turns') + 1] == '7'
        assert command[command.index('--setting-sources') + 1] == 'project'
        assert set(present) <= set(command)
        assert not set(absent) & set(command)


class TestChangedFiles:
    def test_returns_added_and_modified_text_files(self, tmp_path: Path):
        repo = git_repo(tmp_path, {'shop/a.py': 'a = 1\n', 'shop/b.py': 'b = 1\n', 'shop/c.py': 'c = 1\n'})
        (repo / 'shop/a.py').write_text('a = 2\n')
        (repo / 'shop/c.py').unlink()
        (repo / 'shop/new.py').write_text('n = 1\n')
        (repo / 'blob.bin').write_bytes(b'\0\1')

        assert run_evals.changed_files(repo) == {'shop/a.py': 'a = 2\n', 'shop/new.py': 'n = 1\n'}


class TestReport:
    def test_flags_case_without_lift(self):
        results = [
            RunResult(case='c', arm='with', run=0, checks=[Check(name='x', passed=True)]),
            RunResult(case='c', arm='without', run=0, checks=[Check(name='x', passed=True)]),
        ]

        assert 'WARN no lift' in run_evals.report(results)

    def test_summary_table_shows_pass_counts_and_lift(self):
        results = [
            RunResult(case='c', arm='with', run=0, checks=[Check(name='x', passed=True)]),
            RunResult(case='c', arm='with', run=1, checks=[Check(name='x', passed=False)]),
            RunResult(case='c', arm='without', run=0, checks=[Check(name='x', passed=False)]),
            RunResult(case='t', arm='with', run=0, checks=[Check(name='x', passed=True)]),
        ]

        table = run_evals.summary_table(results)

        assert '| `c` | 1/2 | 0/1 | +0.50 |' in table
        assert '| `t` | 1/1 | - | - |' in table

    @pytest.mark.parametrize(
        ('result', 'word'),
        [
            (RunResult(case='c', arm='with', run=0, checks=[Check(name='x', passed=True)]), 'PASS'),
            (RunResult(case='c', arm='with', run=0, checks=[Check(name='x', passed=False)]), 'FAIL'),
            (RunResult(case='c', arm='without', run=0, checks=[Check(name='x', passed=False)]), 'MISS'),
            (RunResult(case='c', arm='with', run=0, error='boom'), 'ERROR'),
        ],
    )
    def test_status_word(self, result: RunResult, word: str):
        assert run_evals.status_word(result) == word


FAKE_CLAUDE = """#!/bin/sh
mkdir -p shop
printf 'def unit_count():\\n    return 1\\n' > shop/orders.py
cat "$FAKE_STREAM"
"""


class TestRunOne:
    def test_end_to_end_with_fake_claude(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        bin_dir = tmp_path / 'bin'
        bin_dir.mkdir()
        (bin_dir / 'claude').write_text(FAKE_CLAUDE)
        (bin_dir / 'claude').chmod(0o755)
        monkeypatch.setenv('PATH', f'{bin_dir}:{run_evals.os.environ["PATH"]}')
        monkeypatch.setenv('EVAL_WORK_ROOT', str(tmp_path / 'work'))
        fake_stream = tmp_path / 'stream.jsonl'
        fake_stream.write_text(
            stream(
                {'type': 'system', 'subtype': 'init', 'model': 'fake'},
                tool_use('Skill', {'skill': 'python-powers:no-needless-abstractions'}),
                {'type': 'result', 'subtype': 'success', 'total_cost_usd': 0.01, 'num_turns': 2},
            )
        )
        monkeypatch.setenv('FAKE_STREAM', str(fake_stream))
        results_dir = tmp_path / 'results'
        results_dir.mkdir()
        case = Case(
            name='c',
            prompt='p',
            expect=('no-needless-abstractions',),
            files=('shop/*.py',),
            must=(r'def unit_count\(',),
            forbid_files=('shop/utils.py',),
        )
        args = argparse.Namespace(model=None, plugin_dir='/plugin', timeout=30, keep_workdirs=False)

        result = run_evals.run_one(case=case, arm='with', run=0, args=args, results_dir=results_dir)

        assert result.error is None
        assert result.passed
        assert result.trace == Trace(
            skills=['no-needless-abstractions'], commands=[], model='fake', cost_usd=0.01, turns=2, subtype='success'
        )
        assert (results_dir / 'c-with-0.stream.jsonl').exists()
        assert 'def unit_count' in (results_dir / 'c-with-0.changed.txt').read_text()
        assert not (tmp_path / 'work' / 'python-powers-evals' / 'results' / 'c-with-0').exists()
