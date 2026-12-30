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
  if [[ "$sample" == google-adk-py ]]; then
    # Checked by hand, as their metadata cannot be matched exactly:
    # antlr4-python3-runtime says only "BSD" (ANTLR is BSD-3-Clause), tiktoken
    # holds the full MIT text, and a2ui-agent-sdk and a2ui-core declare none
    # (A2UI is Apache-2.0).
    UV_PROJECT="$sample" mise run licenses python \
      --ignore-package antlr4-python3-runtime --ignore-package tiktoken \
      --ignore-package a2ui-agent-sdk --ignore-package a2ui-core
  else
    UV_PROJECT="$sample" mise run licenses python
  fi
  if [[ "$sample" == langgraph-py ]]; then
    # orjson (via langgraph-sdk and langsmith): no fixed version published yet.
    uv audit --project "$sample" --locked \
      --ignore-until-fixed PYSEC-2026-4403 --ignore-until-fixed PYSEC-2026-4404 \
      --ignore-until-fixed PYSEC-2026-4405 --ignore-until-fixed PYSEC-2026-4406
  else
    uv audit --project "$sample" --locked
  fi
  ty check --project "$sample" --error-on-warning
  check/sample-e2e.sh "$sample"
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
  check/sample-e2e.sh "${project%/*}"
done
biome check --write

# Check for uncommitted changes
git diff --exit-code
