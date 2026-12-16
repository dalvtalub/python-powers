import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

HOOKS_DIR = Path(__file__).parent
CHECK_EDIT = HOOKS_DIR / 'check_edit.py'
SESSION_START = HOOKS_DIR / 'session_start.sh'
SYSTEM_PATH = '/usr/bin:/bin'
MODULE = 'import os\n\n\ndef total(prices: list[int]) -> int:\n    return sum(prices)\n'


def run_check(event: dict, path: str = SYSTEM_PATH) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK_EDIT)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, 'PATH': path},
    )


def edit_event(file_path: Path, cwd: Path, new_string: str) -> dict:
    return {
        'tool_name': 'Edit',
        'tool_input': {'file_path': str(file_path), 'old_string': 'x', 'new_string': new_string},
        'cwd': str(cwd),
    }


def write_event(file_path: Path, cwd: Path) -> dict:
    return {'tool_name': 'Write', 'tool_input': {'file_path': str(file_path), 'content': ''}, 'cwd': str(cwd)}


def fake_tool(bin_dir: Path, name: str, output: str, exit_code: int) -> Path:
    bin_dir.mkdir(parents=True, exist_ok=True)
    tool = bin_dir / name
    tool.write_text(f"#!/bin/sh\ncat <<'EOF'\n{output}\nEOF\nexit {exit_code}\n")
    tool.chmod(0o755)
    return tool


def background_context(result: subprocess.CompletedProcess[str]) -> str:
    return json.loads(result.stdout)['hookSpecificOutput']['additionalContext']


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / 'pyproject.toml').write_text('[project]\nname = "demo"\nversion = "0"\n')
    (tmp_path / 'module.py').write_text(MODULE)
    return tmp_path


class TestCheckEdit:
    def test_blocks_on_problems_in_edited_lines(self, project: Path):
        fake_tool(project / '.venv' / 'bin', 'ruff', 'module.py:5:5: F821 Undefined name `prices`', exit_code=1)

        result = run_check(edit_event(project / 'module.py', project, new_string='    return sum(prices)'))

        assert result.returncode == 2
        assert 'ruff: module.py:5:5: F821' in result.stderr

    def test_reports_problems_outside_edited_lines_without_blocking(self, project: Path):
        fake_tool(project / '.venv' / 'bin', 'ruff', 'module.py:1:8: F401 `os` imported but unused', exit_code=1)

        result = run_check(edit_event(project / 'module.py', project, new_string='    return sum(prices)'))

        assert result.returncode == 0
        assert '1 problem(s) outside the lines you edited' in background_context(result)
        assert 'ruff: module.py:1:8: F401' in background_context(result)

    def test_treats_a_written_file_as_edited_everywhere(self, project: Path):
        fake_tool(project / '.venv' / 'bin', 'ruff', 'module.py:1:8: F401 `os` imported but unused', exit_code=1)

        result = run_check(write_event(project / 'module.py', project))

        assert result.returncode == 2
        assert 'F401' in result.stderr

    def test_treats_whole_file_as_edited_when_new_text_is_not_found(self, project: Path):
        fake_tool(project / '.venv' / 'bin', 'ruff', 'module.py:1:8: F401 `os` imported but unused', exit_code=1)

        result = run_check(edit_event(project / 'module.py', project, new_string=''))

        assert result.returncode == 2

    def test_locates_every_multi_edit(self, project: Path):
        fake_tool(project / '.venv' / 'bin', 'ruff', 'module.py:1:8: F401 `os` imported but unused', exit_code=1)
        event = {
            'tool_name': 'MultiEdit',
            'tool_input': {
                'file_path': str(project / 'module.py'),
                'edits': [{'new_string': '    return sum(prices)'}, {'new_string': 'import os'}],
            },
            'cwd': str(project),
        }

        result = run_check(event)

        assert result.returncode == 2

    def test_passes_clean_file_silently(self, project: Path):
        fake_tool(project / '.venv' / 'bin', 'ruff', '', exit_code=0)

        result = run_check(write_event(project / 'module.py', project))

        assert result.returncode == 0
        assert result.stdout == ''
        assert result.stderr == ''

    def test_reports_a_tool_that_cannot_run_without_blocking(self, project: Path):
        fake_tool(project / '.venv' / 'bin', 'ruff', 'ruff failed: invalid ruff.toml', exit_code=2)

        result = run_check(write_event(project / 'module.py', project))

        assert result.returncode == 0
        assert 'ruff could not check the file (exit 2): ruff failed: invalid ruff.toml' in background_context(result)

    def test_ignores_non_python_files(self, project: Path):
        fake_tool(project / '.venv' / 'bin', 'ruff', 'notes.md:1:1: E999 nope', exit_code=1)
        notes = project / 'notes.md'
        notes.write_text('import os\n')

        result = run_check(write_event(notes, project))

        assert result.returncode == 0

    def test_resolves_relative_path_against_cwd(self, project: Path):
        fake_tool(project / '.venv' / 'bin', 'ruff', 'module.py:1:8: F401 `os` imported but unused', exit_code=1)

        result = run_check(write_event(Path('module.py'), project))

        assert result.returncode == 2

    def test_finds_workspace_virtualenv_above_the_package(self, tmp_path: Path):
        (tmp_path / '.git').mkdir()
        fake_tool(tmp_path / '.venv' / 'bin', 'ruff', 'module.py:1:8: F401 `os` imported but unused', exit_code=1)
        package = tmp_path / 'packages' / 'api'
        package.mkdir(parents=True)
        (package / 'pyproject.toml').write_text('[project]\nname = "api"\nversion = "0"\n')
        (package / 'module.py').write_text(MODULE)

        result = run_check(write_event(package / 'module.py', package))

        assert result.returncode == 2

    def test_skips_tool_on_path_that_the_project_does_not_configure(self, project: Path):
        bin_dir = project / 'global-bin'
        fake_tool(bin_dir, 'ty', 'module.py:1:1: error[x] from a global ty', exit_code=1)

        result = run_check(write_event(project / 'module.py', project), path=f'{bin_dir}:{SYSTEM_PATH}')

        assert result.returncode == 0
        assert result.stderr == ''

    def test_uses_tool_on_path_that_the_project_configures(self, project: Path):
        (project / 'ty.toml').write_text('')
        bin_dir = project / 'global-bin'
        fake_tool(bin_dir, 'ty', 'module.py:1:1: error[x] from a global ty', exit_code=1)

        result = run_check(write_event(project / 'module.py', project), path=f'{bin_dir}:{SYSTEM_PATH}')

        assert result.returncode == 2
        assert 'ty: module.py:1:1: error[x]' in result.stderr

    @pytest.mark.skipif(shutil.which('uvx') is None, reason='needs uvx to fetch ruff')
    def test_runs_real_ruff_without_rewriting_the_file(self, project: Path):
        (project / 'ruff.toml').write_text('')

        result = run_check(write_event(project / 'module.py', project), path=os.environ['PATH'])

        assert result.returncode == 2
        assert 'F401' in result.stderr
        assert (project / 'module.py').read_text() == MODULE


IMPORT_LINTER_CONFIG = '\n[tool.importlinter]\nroot_package = "shop"\n'
BROKEN_CONTRACT = """Broken contracts
----------------

Layers point inward
-------------------

shop.domain is not allowed to import shop.infrastructure:

-   shop.domain.orders -> shop.infrastructure.db (l.1)
"""


class TestInfrastructureTools:
    def test_blocks_on_hadolint_problems_in_a_dockerfile(self, tmp_path: Path):
        dockerfile = tmp_path / 'Dockerfile'
        dockerfile.write_text('FROM python\n')
        bin_dir = tmp_path / 'global-bin'
        fake_tool(bin_dir, 'hadolint', f'{dockerfile}:1 DL3006 warning: Always tag the version of an image', 1)

        result = run_check(write_event(dockerfile, tmp_path), path=f'{bin_dir}:{SYSTEM_PATH}')

        assert result.returncode == 2
        assert 'hadolint: ' in result.stderr
        assert 'DL3006' in result.stderr

    def test_reports_hadolint_problem_outside_edited_lines_without_blocking(self, tmp_path: Path):
        dockerfile = tmp_path / 'Dockerfile.prod'
        dockerfile.write_text('FROM python\nWORKDIR /app\nCOPY . .\n')
        bin_dir = tmp_path / 'global-bin'
        fake_tool(bin_dir, 'hadolint', f'{dockerfile}:1 DL3006 warning: Always tag the version of an image', 1)

        result = run_check(edit_event(dockerfile, tmp_path, new_string='COPY . .'), path=f'{bin_dir}:{SYSTEM_PATH}')

        assert result.returncode == 0
        assert 'DL3006' in background_context(result)

    def test_runs_shellcheck_on_shell_scripts(self, tmp_path: Path):
        script = tmp_path / 'deploy.sh'
        script.write_text('echo $1\n')
        bin_dir = tmp_path / 'global-bin'
        fake_tool(bin_dir, 'shellcheck', f'{script}:1:6: note: Double quote to prevent globbing. [SC2086]', 1)

        result = run_check(write_event(script, tmp_path), path=f'{bin_dir}:{SYSTEM_PATH}')

        assert result.returncode == 2
        assert 'SC2086' in result.stderr

    def test_runs_actionlint_only_on_github_workflows(self, tmp_path: Path):
        workflows = tmp_path / '.github' / 'workflows'
        workflows.mkdir(parents=True)
        workflow = workflows / 'checks.yml'
        workflow.write_text('on: push\n')
        other_yaml = tmp_path / 'config.yml'
        other_yaml.write_text('on: push\n')
        bin_dir = tmp_path / 'global-bin'
        fake_tool(bin_dir, 'actionlint', 'checks.yml:1:1: "jobs" section is missing [syntax-check]', 1)
        path = f'{bin_dir}:{SYSTEM_PATH}'

        workflow_result = run_check(write_event(workflow, tmp_path), path=path)
        other_result = run_check(write_event(other_yaml, tmp_path), path=path)

        assert workflow_result.returncode == 2
        assert 'syntax-check' in workflow_result.stderr
        assert other_result.returncode == 0
        assert other_result.stdout == ''

    def test_skips_infrastructure_files_when_the_linter_is_not_installed(self, tmp_path: Path):
        dockerfile = tmp_path / 'Dockerfile'
        dockerfile.write_text('FROM python\n')

        result = run_check(write_event(dockerfile, tmp_path))

        assert result.returncode == 0
        assert result.stdout == ''
        assert result.stderr == ''

    def test_blocks_when_the_edited_module_breaks_an_import_contract(self, project: Path):
        (project / 'pyproject.toml').write_text((project / 'pyproject.toml').read_text() + IMPORT_LINTER_CONFIG)
        module = project / 'shop' / 'domain' / 'orders.py'
        module.parent.mkdir(parents=True)
        module.write_text('import shop.infrastructure.db\n')
        fake_tool(project / '.venv' / 'bin', 'lint-imports', BROKEN_CONTRACT, exit_code=1)

        result = run_check(write_event(module, project))

        assert result.returncode == 2
        assert 'import-linter: orders.py:1: shop.domain.orders imports shop.infrastructure.db' in result.stderr

    def test_reports_contract_broken_by_another_module_without_blocking(self, project: Path):
        (project / 'pyproject.toml').write_text((project / 'pyproject.toml').read_text() + IMPORT_LINTER_CONFIG)
        fake_tool(project / '.venv' / 'bin', 'lint-imports', BROKEN_CONTRACT, exit_code=1)

        result = run_check(write_event(project / 'module.py', project))

        assert result.returncode == 0
        assert 'shop.domain.orders imports shop.infrastructure.db' in background_context(result)

    def test_skips_import_linter_when_the_project_has_no_contracts(self, project: Path):
        bin_dir = project / 'global-bin'
        fake_tool(bin_dir, 'lint-imports', BROKEN_CONTRACT, exit_code=1)

        result = run_check(write_event(project / 'module.py', project), path=f'{bin_dir}:{SYSTEM_PATH}')

        assert result.returncode == 0
        assert result.stdout == ''


class TestSessionStart:
    @pytest.mark.parametrize('marker', ['pyproject.toml', 'requirements.txt', 'uv.lock'])
    def test_prints_rules_index_in_a_python_project(self, tmp_path: Path, marker: str):
        (tmp_path / marker).write_text('')

        result = run_session_start(tmp_path)

        assert result.stdout == (HOOKS_DIR / 'rules-index.md').read_text()

    def test_prints_rules_index_when_git_tracks_python_files(self, tmp_path: Path):
        (tmp_path / 'src').mkdir()
        (tmp_path / 'src' / 'app.py').write_text('')
        subprocess.run(['git', 'init', '-q'], cwd=tmp_path, check=True)
        subprocess.run(['git', 'add', '-A'], cwd=tmp_path, check=True)

        result = run_session_start(tmp_path)

        assert result.stdout.startswith('# python-powers')

    def test_prints_nothing_outside_python_projects(self, tmp_path: Path):
        (tmp_path / 'index.js').write_text('')

        result = run_session_start(tmp_path)

        assert result.returncode == 0
        assert result.stdout == ''


def run_session_start(project_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ['sh', str(SESSION_START)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, 'CLAUDE_PROJECT_DIR': str(project_dir)},
    )
