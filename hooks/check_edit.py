# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

PYTHON_SUFFIXES = {'.py', '.pyi'}
SHELL_SUFFIXES = {'.sh', '.bash'}
WORKFLOW_SUFFIXES = {'.yml', '.yaml'}
TOOL_TIMEOUT_SECONDS = 50
BLOCKING_EXIT_CODE = 2
MAX_REPORTED_IN_EDIT = 30
MAX_REPORTED_ELSEWHERE = 5
EDIT_MARGIN_LINES = 1
DIAGNOSTIC_LINE = re.compile(r'^.+?:(\d+)(?::\d+)?:? ')
TOOL_SUMMARY_LINE = re.compile(r'^Found \d+ (diagnostic|error)')
IMPORT_CHAIN_LINE = re.compile(r'^[\s-]*([\w.]+) -> ([\w.]+) \(l\.(\d+)')


@dataclass(frozen=True)
class Diagnostic:
    text: str
    line: int | None
    in_edited_file: bool = True


@dataclass(frozen=True)
class Tool:
    name: str
    binary: str
    arguments: list[str]
    checks: Callable[[Path], bool]
    parse: Callable[[str, Path, Path], list[Diagnostic]]
    config_files: list[str]
    pyproject_section: str | None
    needs_config: bool
    runs_through_uvx: bool
    takes_file: bool


@dataclass(frozen=True)
class ToolRun:
    tool: str
    diagnostics: list[Diagnostic]
    failure: str | None = None


def is_python(path: Path) -> bool:
    return path.suffix in PYTHON_SUFFIXES


def is_dockerfile(path: Path) -> bool:
    name = path.name.lower()
    return name in {'dockerfile', 'containerfile'} or name.startswith('dockerfile.') or name.endswith('.dockerfile')


def is_shell_script(path: Path) -> bool:
    return path.suffix in SHELL_SUFFIXES


def is_github_workflow(path: Path) -> bool:
    return path.suffix in WORKFLOW_SUFFIXES and path.parent.name == 'workflows' and path.parent.parent.name == '.github'


def parse_line_diagnostics(output: str, file_path: Path, project_root: Path) -> list[Diagnostic]:
    return [
        Diagnostic(text=line, line=diagnostic_line(line))
        for line in output.splitlines()
        if line.strip() and not TOOL_SUMMARY_LINE.match(line)
    ]


def parse_import_linter(output: str, file_path: Path, project_root: Path) -> list[Diagnostic]:
    edited_module = module_name(file_path=file_path, project_root=project_root)
    diagnostics = []
    for line in output.splitlines():
        match = IMPORT_CHAIN_LINE.match(line)
        if match is None:
            continue
        importer, imported, line_number = match.groups()
        in_edited_file = edited_module == importer or edited_module.endswith(f'.{importer}')
        location = f'{file_path.name}:{line_number}: ' if in_edited_file else ''
        diagnostics.append(
            Diagnostic(
                text=f'{location}{importer} imports {imported}, which a contract forbids',
                line=int(line_number),
                in_edited_file=in_edited_file,
            )
        )
    if not diagnostics:
        return [Diagnostic(text='broken contracts; run lint-imports for details', line=None, in_edited_file=False)]
    return diagnostics


def module_name(file_path: Path, project_root: Path) -> str:
    parts = list(file_path.relative_to(project_root).with_suffix('').parts)
    if parts[-1] == '__init__':
        parts.pop()
    return '.'.join(parts)


TOOLS = [
    Tool(
        name='ruff',
        binary='ruff',
        arguments=['check', '--no-fix', '--force-exclude', '--quiet', '--output-format', 'concise'],
        checks=is_python,
        parse=parse_line_diagnostics,
        config_files=['ruff.toml', '.ruff.toml'],
        pyproject_section='[tool.ruff',
        needs_config=True,
        runs_through_uvx=True,
        takes_file=True,
    ),
    Tool(
        name='ty',
        binary='ty',
        arguments=['check', '--output-format', 'concise'],
        checks=is_python,
        parse=parse_line_diagnostics,
        config_files=['ty.toml'],
        pyproject_section='[tool.ty',
        needs_config=True,
        runs_through_uvx=True,
        takes_file=True,
    ),
    Tool(
        name='import-linter',
        binary='lint-imports',
        arguments=['--no-cache'],
        checks=is_python,
        parse=parse_import_linter,
        config_files=['.importlinter'],
        pyproject_section='[tool.importlinter',
        needs_config=True,
        runs_through_uvx=False,
        takes_file=False,
    ),
    Tool(
        name='hadolint',
        binary='hadolint',
        arguments=['--no-color'],
        checks=is_dockerfile,
        parse=parse_line_diagnostics,
        config_files=[],
        pyproject_section=None,
        needs_config=False,
        runs_through_uvx=False,
        takes_file=True,
    ),
    Tool(
        name='shellcheck',
        binary='shellcheck',
        arguments=['--format', 'gcc'],
        checks=is_shell_script,
        parse=parse_line_diagnostics,
        config_files=[],
        pyproject_section=None,
        needs_config=False,
        runs_through_uvx=False,
        takes_file=True,
    ),
    Tool(
        name='actionlint',
        binary='actionlint',
        arguments=['-no-color', '-oneline'],
        checks=is_github_workflow,
        parse=parse_line_diagnostics,
        config_files=[],
        pyproject_section=None,
        needs_config=False,
        runs_through_uvx=False,
        takes_file=True,
    ),
]


def main() -> int:
    event = json.load(sys.stdin)
    file_path = edited_file(event)
    if file_path is None:
        return 0
    tools = [tool for tool in TOOLS if tool.checks(file_path)]
    if not tools:
        return 0
    project_root = find_project_root(file_path)
    directories = search_directories(file_path=file_path, project_root=project_root)
    runs = [
        run
        for tool in tools
        if (run := run_tool(tool=tool, file_path=file_path, project_root=project_root, directories=directories))
    ]
    edited = edited_lines(event=event, file_path=file_path)
    in_edit = []
    elsewhere = []
    for run in runs:
        for diagnostic in run.diagnostics:
            target = in_edit if is_in_edit(diagnostic=diagnostic, edited=edited) else elsewhere
            target.append(f'{run.tool}: {diagnostic.text}')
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


def edited_file(event: dict) -> Path | None:
    raw_path = event.get('tool_input', {}).get('file_path')
    if not raw_path:
        return None
    path = Path(raw_path)
    if not path.is_absolute():
        path = Path(event.get('cwd', '.')) / path
    if not path.is_file():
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
    file_arguments = [str(file_path)] if tool.takes_file else []
    try:
        result = subprocess.run(
            [*command, *tool.arguments, *file_arguments],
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
    return ToolRun(tool=tool.name, diagnostics=tool.parse(result.stdout, file_path, project_root))


def tool_command(tool: Tool, directories: list[Path]) -> list[str] | None:
    for directory in directories:
        for binary in (
            directory / '.venv' / 'bin' / tool.binary,
            directory / '.venv' / 'Scripts' / f'{tool.binary}.exe',
        ):
            if binary.is_file():
                return [str(binary)]
    if tool.needs_config and not is_configured(tool=tool, directories=directories):
        return None
    installed = shutil.which(tool.binary)
    if installed:
        return [installed]
    if tool.runs_through_uvx and shutil.which('uvx'):
        return ['uvx', '--quiet', tool.binary]
    return None


def is_configured(tool: Tool, directories: list[Path]) -> bool:
    for directory in directories:
        if any((directory / name).is_file() for name in tool.config_files):
            return True
        pyproject = directory / 'pyproject.toml'
        if (
            tool.pyproject_section
            and pyproject.is_file()
            and tool.pyproject_section in pyproject.read_text(errors='replace')
        ):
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


def diagnostic_line(text: str) -> int | None:
    match = DIAGNOSTIC_LINE.match(text)
    return int(match.group(1)) if match else None


def is_in_edit(diagnostic: Diagnostic, edited: set[int] | None) -> bool:
    if not diagnostic.in_edited_file:
        return False
    if edited is None or diagnostic.line is None:
        return True
    return diagnostic.line in edited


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
