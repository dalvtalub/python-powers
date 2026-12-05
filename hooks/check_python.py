# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import subprocess
import sys

PYTHON_SUFFIXES = {'.py', '.pyi'}
TOOL_TIMEOUT_SECONDS = 50
BLOCKING_EXIT_CODE = 2


@dataclass(frozen=True)
class Tool:
    name: str
    arguments: list[str]
    config_files: list[str]
    pyproject_section: str


TOOLS = [
    Tool(
        name='ruff',
        arguments=['check', '--no-fix', '--force-exclude', '--quiet', '--output-format', 'concise'],
        config_files=['ruff.toml', '.ruff.toml'],
        pyproject_section='[tool.ruff',
    ),
    Tool(
        name='ty',
        arguments=['check', '--output-format', 'concise'],
        config_files=['ty.toml'],
        pyproject_section='[tool.ty',
    ),
]


def main() -> int:
    event = json.load(sys.stdin)
    file_path = edited_python_file(event)
    if file_path is None:
        return 0
    project_root = find_project_root(file_path)
    reports = [report for tool in TOOLS if (report := run_tool(tool, file_path, project_root))]
    if not reports:
        return 0
    print(
        f'python-powers: checks found problems in {file_path}. Fix the ones your change introduced; '
        'tell the user about pre-existing ones instead of fixing unrelated code.\n\n' + '\n\n'.join(reports),
        file=sys.stderr,
    )
    return BLOCKING_EXIT_CODE


def edited_python_file(event: dict) -> Path | None:
    raw_path = event.get('tool_input', {}).get('file_path')
    if not raw_path:
        return None
    path = Path(raw_path)
    if not path.is_absolute():
        path = Path(event.get('cwd', '.')) / path
    if path.suffix not in PYTHON_SUFFIXES or not path.is_file():
        return None
    return path


def find_project_root(file_path: Path) -> Path:
    for directory in file_path.parents:
        if (directory / 'pyproject.toml').is_file() or (directory / '.git').exists():
            return directory
    return file_path.parent


def run_tool(tool: Tool, file_path: Path, project_root: Path) -> str | None:
    command = tool_command(tool, project_root)
    if command is None:
        return None
    try:
        result = subprocess.run(
            [*command, *tool.arguments, str(file_path)],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=TOOL_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return None
    if result.returncode != 1:
        return None
    return f'{tool.name}:\n{result.stdout.strip()}'


def tool_command(tool: Tool, project_root: Path) -> list[str] | None:
    project_binary = project_root / '.venv' / 'bin' / tool.name
    if project_binary.is_file():
        return [str(project_binary)]
    installed = shutil.which(tool.name)
    if installed:
        return [installed]
    if shutil.which('uvx') and is_configured(tool, project_root):
        return ['uvx', '--quiet', tool.name]
    return None


def is_configured(tool: Tool, project_root: Path) -> bool:
    if any((project_root / name).is_file() for name in tool.config_files):
        return True
    pyproject = project_root / 'pyproject.toml'
    return pyproject.is_file() and tool.pyproject_section in pyproject.read_text()


if __name__ == '__main__':
    sys.exit(main())
