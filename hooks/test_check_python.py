import json
from pathlib import Path
import subprocess
import sys

import pytest

HOOK = Path(__file__).with_name('check_python.py')
UNUSED_IMPORT = 'import os\n'
CLEAN_CODE = 'def total(prices: list[int]) -> int:\n    return sum(prices)\n'


def run_hook(event: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        check=False,
    )


def edit_event(file_path: Path, cwd: Path) -> dict:
    return {'tool_name': 'Edit', 'tool_input': {'file_path': str(file_path)}, 'cwd': str(cwd)}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / 'pyproject.toml').write_text('[project]\nname = "demo"\nversion = "0"\n\n[tool.ruff]\n')
    return tmp_path


def test_reports_lint_problems_to_claude(project: Path):
    module = project / 'module.py'
    module.write_text(UNUSED_IMPORT)

    result = run_hook(edit_event(module, project))

    assert result.returncode == 2
    assert 'F401' in result.stderr


def test_passes_clean_file(project: Path):
    module = project / 'module.py'
    module.write_text(CLEAN_CODE)

    result = run_hook(edit_event(module, project))

    assert result.returncode == 0
    assert result.stderr == ''


def test_does_not_rewrite_the_file(project: Path):
    module = project / 'module.py'
    module.write_text(UNUSED_IMPORT)

    run_hook(edit_event(module, project))

    assert module.read_text() == UNUSED_IMPORT


def test_ignores_non_python_files(project: Path):
    notes = project / 'notes.md'
    notes.write_text('import os\n')

    result = run_hook(edit_event(notes, project))

    assert result.returncode == 0


def test_resolves_relative_path_against_cwd(project: Path):
    (project / 'module.py').write_text(UNUSED_IMPORT)

    result = run_hook(edit_event(Path('module.py'), project))

    assert result.returncode == 2
