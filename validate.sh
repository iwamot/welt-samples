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
for project in */pyproject.toml; do
  sample="${project%/*}"
  uv sync --project "$sample" --locked
  UV_PROJECT="$sample" mise run licenses python
  uv audit --project "$sample" --locked
  ty check --project "$sample" --error-on-warning
  check/sample.sh "$sample"
done
ruff check --fix
ruff format

# TypeScript: the samples share one workspace and lockfile
aube install --frozen-lockfile
# @bufbuild/protobuf (via @ag-ui/encoder): both permissive.
mise run licenses node '(Apache-2.0 AND BSD-3-Clause)'
aube audit --fix update --ignore-unfixable
aube -r run typecheck
for project in */package.json; do
  check/sample.sh "${project%/*}"
done
biome check --write

# Check for uncommitted changes
git diff --exit-code
