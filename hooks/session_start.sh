#!/bin/sh
project_dir="${CLAUDE_PROJECT_DIR:-$PWD}"

is_python_project() {
  for marker in pyproject.toml setup.py setup.cfg requirements.txt Pipfile uv.lock; do
    [ -e "$project_dir/$marker" ] && return 0
  done
  if git -C "$project_dir" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    [ -n "$(git -C "$project_dir" ls-files -- '*.py' '*.pyi' 2>/dev/null | head -n 1)" ]
    return
  fi
  [ -n "$(find "$project_dir" -maxdepth 3 -name '*.py' -not -path '*/.*' 2>/dev/null | head -n 1)" ]
}

if is_python_project; then
  cat "$(dirname "$0")/rules-index.md"
fi
