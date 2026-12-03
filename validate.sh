#!/bin/bash
set -e

# mise
eval "$(mise activate bash)"
mise fmt
mise install

# Run shared lint tasks
mise run gha-lint
mise run shell-lint

# Python: every sample has its own pyproject.toml, lockfile, and environment
unset VIRTUAL_ENV
UV_PYTHON="$(command -v python)"
export UV_PYTHON
shopt -s nullglob
for project in */pyproject.toml; do
  sample="${project%/*}"
  uv sync --project "$sample" --locked
  UV_PROJECT="$sample" mise run licenses python
  uv audit --project "$sample" --locked
  ty check --project "$sample" --error-on-warning
done
ruff check --fix
ruff format

# Check for uncommitted changes
git diff --exit-code
