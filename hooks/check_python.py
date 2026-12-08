# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

PYTHON_SUFFIXES = {'.py', '.pyi'}
TOOL_TIMEOUT_SECONDS = 50
BLOCKING_EXIT_CODE = 2
MAX_REPORTED_IN_EDIT = 30
MAX_REPORTED_ELSEWHERE = 5
EDIT_MARGIN_LINES = 1
DIAGNOSTIC_LINE = re.compile(r'^.+?:(\d+):\d+: ')
TOOL_SUMMARY_LINE = re.compile(r'^Found \d+ (diagnostic|error)')


@dataclass(frozen=True)
class Tool:
    name: str
    arguments: list[str]
    config_files: list[str]
    pyproject_section: str


@dataclass(frozen=True)
class ToolRun:
    tool: str
    diagnostics: list[str]
    failure: str | None = None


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
    directories = search_directories(file_path=file_path, project_root=project_root)
    runs = [
        run
        for tool in TOOLS
        if (run := run_tool(tool=tool, file_path=file_path, project_root=project_root, directories=directories))
    ]
    edited = edited_lines(event=event, file_path=file_path)
    in_edit = []
    elsewhere = []
    for run in runs:
        for diagnostic in run.diagnostics:
            target = in_edit if is_in_edit(diagnostic=diagnostic, edited=edited) else elsewhere
            target.append(f'{run.tool}: {diagnostic}')
    failures = [run.failure for run in runs if run.failure]
    if in_edit:
        print(
            blocking_report(file_path=file_path, in_edit=in_edit, elsewhere=elsewhere, failures=failures),
            file=sys.stderr,
        )
        return BLOCKING_EXIT_CODE
    if elsewhere or failures:
        context = background_report(file_path=file_path, elsewhere=elsewhere, failures=failures)
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': context}}))
    return 0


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


def search_directories(file_path: Path, project_root: Path) -> list[Path]:
    parents = list(file_path.parents)
    for index, directory in enumerate(parents):
        if (directory / '.git').exists():
            return parents[: index + 1]
    return parents[: parents.index(project_root) + 1]


def run_tool(tool: Tool, file_path: Path, project_root: Path, directories: list[Path]) -> ToolRun | None:
    command = tool_command(tool=tool, directories=directories)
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
        return ToolRun(tool=tool.name, diagnostics=[], failure=f'{tool.name} did not finish in {TOOL_TIMEOUT_SECONDS}s')
    if result.returncode == 0:
        return ToolRun(tool=tool.name, diagnostics=[])
    if result.returncode != 1:
        details = (result.stderr.strip() or result.stdout.strip()).splitlines()
        reason = details[-1] if details else 'no output'
        return ToolRun(
            tool=tool.name,
            diagnostics=[],
            failure=f'{tool.name} could not check the file (exit {result.returncode}): {reason}',
        )
    lines = [line for line in result.stdout.splitlines() if line.strip() and not TOOL_SUMMARY_LINE.match(line)]
    return ToolRun(tool=tool.name, diagnostics=lines)


def tool_command(tool: Tool, directories: list[Path]) -> list[str] | None:
    for directory in directories:
        for binary in (directory / '.venv' / 'bin' / tool.name, directory / '.venv' / 'Scripts' / f'{tool.name}.exe'):
            if binary.is_file():
                return [str(binary)]
    if not is_configured(tool=tool, directories=directories):
        return None
    installed = shutil.which(tool.name)
    if installed:
        return [installed]
    if shutil.which('uvx'):
        return ['uvx', '--quiet', tool.name]
    return None


def is_configured(tool: Tool, directories: list[Path]) -> bool:
    for directory in directories:
        if any((directory / name).is_file() for name in tool.config_files):
            return True
        pyproject = directory / 'pyproject.toml'
        if pyproject.is_file() and tool.pyproject_section in pyproject.read_text(errors='replace'):
            return True
    return False


def edited_lines(event: dict, file_path: Path) -> set[int] | None:
    tool_input = event.get('tool_input', {})
    if event.get('tool_name') == 'MultiEdit':
        new_texts = [edit.get('new_string', '') for edit in tool_input.get('edits', [])]
    elif event.get('tool_name') == 'Edit':
        new_texts = [tool_input.get('new_string', '')]
    else:
        return None
    text = file_path.read_text(errors='replace')
    lines: set[int] = set()
    for new_text in new_texts:
        located = locate(text=text, fragment=new_text)
        if located is None:
            return None
        lines |= located
    return lines


def locate(text: str, fragment: str) -> set[int] | None:
    if not fragment.strip():
        return None
    lines: set[int] = set()
    start = text.find(fragment)
    if start == -1:
        return None
    while start != -1:
        first = text.count('\n', 0, start) + 1
        last = first + fragment.rstrip('\n').count('\n')
        lines.update(range(first - EDIT_MARGIN_LINES, last + EDIT_MARGIN_LINES + 1))
        start = text.find(fragment, start + len(fragment))
    return lines


def is_in_edit(diagnostic: str, edited: set[int] | None) -> bool:
    if edited is None:
        return True
    match = DIAGNOSTIC_LINE.match(diagnostic)
    return match is None or int(match.group(1)) in edited


def blocking_report(file_path: Path, in_edit: list[str], elsewhere: list[str], failures: list[str]) -> str:
    sections = [
        f'python-powers: checks found problems in the code you just wrote in {file_path}. Fix them.',
        capped(diagnostics=in_edit, limit=MAX_REPORTED_IN_EDIT),
    ]
    if elsewhere:
        sections.append(elsewhere_summary(elsewhere))
    sections.extend(failures)
    return '\n\n'.join(sections)


def background_report(file_path: Path, elsewhere: list[str], failures: list[str]) -> str:
    sections = [f'python-powers: checked {file_path}.']
    if elsewhere:
        sections.append(elsewhere_summary(elsewhere))
    sections.extend(failures)
    return '\n\n'.join(sections)


def elsewhere_summary(elsewhere: list[str]) -> str:
    return (
        f'{len(elsewhere)} problem(s) outside the lines you edited, most likely pre-existing. '
        'Fix one only if your change caused it (a renamed name still used elsewhere, an import you made unused); '
        'mention the rest to the user instead of fixing unrelated code.\n'
        + capped(diagnostics=elsewhere, limit=MAX_REPORTED_ELSEWHERE)
    )


def capped(diagnostics: list[str], limit: int) -> str:
    shown = diagnostics[:limit]
    hidden = len(diagnostics) - len(shown)
    return '\n'.join([*shown, f'... and {hidden} more'] if hidden else shown)


if __name__ == '__main__':
    sys.exit(main())
