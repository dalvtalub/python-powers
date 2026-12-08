# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
import json
from pathlib import Path
import re
import sys

import yaml

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / 'skills'
PLUGIN_NAME = 'python-powers'
PLUGIN_MANIFEST = '.claude-plugin/plugin.json'
MARKETPLACE_MANIFEST = '.claude-plugin/marketplace.json'
HOOKS_FILE = 'hooks/hooks.json'
RULES_INDEX = 'hooks/rules-index.md'
README = 'README.md'
CHANGELOG = 'CHANGELOG.md'
ALLOWED_FRONTMATTER_KEYS = {'name', 'description', 'disable-model-invocation'}
SKILL_LINES_TARGET = 150
SKILL_LINES_LIMIT = 300
SKILL_WORDS_LIMIT = 1500
DESCRIPTION_CHARS_LIMIT = 1024
FRONTMATTER = re.compile(r'\A---\n(.*?)\n---\n', re.DOTALL)
FENCE = re.compile(r'^\s*```(.*)$')
LINK = re.compile(r'\]\(([^)\s]+)\)')
INDEX_ENTRY = re.compile(rf'^- `{PLUGIN_NAME}:([\w-]+)`', re.MULTILINE)
README_ROW = re.compile(r'^\| `([\w-]+)` \|', re.MULTILINE)
README_RULES_SECTION = re.compile(r'^## Rules\n(.*?)(?=^## |\Z)', re.MULTILINE | re.DOTALL)
PLUGIN_ROOT_VARIABLE = '${CLAUDE_PLUGIN_ROOT}/'


def main() -> int:
    skills = sorted(path for path in SKILLS_DIR.iterdir() if path.is_dir())
    problems = [
        *check_manifests(),
        *check_hooks(),
        *(problem for skill in skills for problem in check_skill(skill)),
        *check_listing(
            name=RULES_INDEX, text=(ROOT / RULES_INDEX).read_text(), entry_pattern=INDEX_ENTRY, skills=skills
        ),
        *check_listing(
            name=f'{README} (Rules section)', text=readme_rules_section(), entry_pattern=README_ROW, skills=skills
        ),
    ]
    failures = [problem for problem in problems if 'warning:' not in problem]
    print('\n'.join(problems) or f'ok: {len(skills)} skills checked')
    return 1 if failures else 0


def check_manifests() -> list[str]:
    plugin, plugin_problems = load_json(PLUGIN_MANIFEST)
    marketplace, marketplace_problems = load_json(MARKETPLACE_MANIFEST)
    if plugin is None or marketplace is None:
        return [*plugin_problems, *marketplace_problems]
    problems = []
    if plugin.get('name') != PLUGIN_NAME:
        problems.append(f'{PLUGIN_MANIFEST}: name must be {PLUGIN_NAME!r}')
    entries = [entry for entry in marketplace.get('plugins', []) if entry.get('name') == PLUGIN_NAME]
    if len(entries) != 1:
        return [*problems, f'{MARKETPLACE_MANIFEST}: expected exactly one {PLUGIN_NAME!r} plugin entry']
    entry = entries[0]
    source = entry.get('source')
    if not isinstance(source, str) or Path(source).is_absolute() or (ROOT / source).resolve() != ROOT:
        problems.append(f'{MARKETPLACE_MANIFEST}: source must be a relative path to the repository root')
    plugin_version = plugin.get('version')
    marketplace_version = entry.get('version')
    if not plugin_version:
        problems.append(f'{PLUGIN_MANIFEST}: version is missing')
    if plugin_version != marketplace_version:
        problems.append(
            f'plugin versions differ: {PLUGIN_MANIFEST}={plugin_version}, {MARKETPLACE_MANIFEST}={marketplace_version}'
        )
    changelog = ROOT / CHANGELOG
    if plugin_version and not (
        changelog.exists() and re.search(rf'^## {re.escape(plugin_version)}\b', changelog.read_text(), re.MULTILINE)
    ):
        problems.append(f'{CHANGELOG}: no "## {plugin_version}" entry for the current version')
    return problems


def check_hooks() -> list[str]:
    hooks, problems = load_json(HOOKS_FILE)
    if hooks is None:
        return problems
    commands = [
        hook.get('command', '')
        for groups in hooks.get('hooks', {}).values()
        for group in groups
        for hook in group.get('hooks', [])
    ]
    for command in commands:
        for referenced in re.findall(rf'{re.escape(PLUGIN_ROOT_VARIABLE)}([^"\s]+)', command):
            if not (ROOT / referenced).exists():
                problems.append(f'{HOOKS_FILE}: command references missing file {referenced!r}')
    return problems


def check_skill(skill: Path) -> list[str]:
    skill_md = skill / 'SKILL.md'
    if not skill_md.exists():
        return [f'{skill.name}: SKILL.md is missing']
    text = skill_md.read_text()
    problems = [*check_frontmatter(skill=skill, text=text), *check_markdown(path=skill_md, text=text)]
    return [f'{skill.name}: {problem}' for problem in problems]


def check_frontmatter(skill: Path, text: str) -> list[str]:
    match = FRONTMATTER.match(text)
    if match is None:
        return ['frontmatter block is missing']
    try:
        meta = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        return [f'frontmatter is not valid YAML: {exc}']
    if not isinstance(meta, dict):
        return ['frontmatter is not a mapping']
    problems = [f'unknown frontmatter key {key!r}' for key in sorted(meta.keys() - ALLOWED_FRONTMATTER_KEYS)]
    if meta.get('name') != skill.name:
        problems.append(f'name {meta.get("name")!r} does not match the folder name {skill.name!r}')
    description = meta.get('description')
    if not isinstance(description, str) or not description.strip():
        return [*problems, 'description is empty']
    if len(description) > DESCRIPTION_CHARS_LIMIT:
        problems.append(f'description is {len(description)} characters, limit {DESCRIPTION_CHARS_LIMIT}')
    if not description.startswith('Use when'):
        problems.append('warning: description should start with "Use when" so it says when to load the skill')
    return problems


def check_markdown(path: Path, text: str) -> list[str]:
    lines = text.splitlines()
    problems = []
    if len(lines) > SKILL_LINES_LIMIT:
        problems.append(f'{len(lines)} lines, limit {SKILL_LINES_LIMIT}')
    elif len(lines) > SKILL_LINES_TARGET:
        problems.append(f'warning: {len(lines)} lines, target {SKILL_LINES_TARGET}')
    words = len(text.split())
    if words > SKILL_WORDS_LIMIT:
        problems.append(f'{words} words, limit {SKILL_WORDS_LIMIT}')
    in_fence = False
    for number, line in enumerate(lines, start=1):
        fence = FENCE.match(line)
        if fence is None:
            continue
        if not in_fence and not fence.group(1).strip():
            problems.append(f'line {number}: code fence without a language tag')
        in_fence = not in_fence
    if in_fence:
        problems.append('code fence is never closed')
    for target in LINK.findall(text):
        target_path = target.split('#')[0]
        if target_path and ':' not in target_path and not (path.parent / target_path).exists():
            problems.append(f'link target {target!r} does not exist')
    return problems


def readme_rules_section() -> str:
    match = README_RULES_SECTION.search((ROOT / README).read_text())
    return match.group(1) if match else ''


def check_listing(name: str, text: str, entry_pattern: re.Pattern[str], skills: list[Path]) -> list[str]:
    listed = entry_pattern.findall(text)
    expected = {skill.name for skill in skills}
    problems = [f'{name}: skill {skill!r} is not listed' for skill in sorted(expected - set(listed))]
    problems.extend(
        f'{name}: lists {skill!r}, which has no skills/{skill}/' for skill in sorted(set(listed) - expected)
    )
    duplicates = sorted({skill for skill in listed if listed.count(skill) > 1})
    problems.extend(f'{name}: lists {skill!r} more than once' for skill in duplicates)
    return problems


def load_json(name: str) -> tuple[dict | None, list[str]]:
    path = ROOT / name
    if not path.exists():
        return None, [f'{name}: file is missing']
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        return None, [f'{name}: not valid JSON: {exc}']
    if not isinstance(data, dict):
        return None, [f'{name}: top level must be an object']
    return data, []


if __name__ == '__main__':
    sys.exit(main())
