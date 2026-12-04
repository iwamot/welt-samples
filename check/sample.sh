#!/bin/bash
# Check that a sample holds a conversation, with a scripted model.
# Usage: check/sample.sh <sample>
set -euo pipefail

cd "$(dirname "$0")/.."
sample="$1"
model_port=18080
relay_port=18081
agent_port=8080

# Every sample listens on 8080, and the check must talk to none but its own
# agent and model.
for port in "$model_port" "$relay_port" "$agent_port"; do
  if (echo >"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
    echo "Port $port is in use; free it to check $sample." >&2
    exit 1
  fi
done

# A Bedrock API key in the environment would take over from AWS credentials, so
# only the sample that calls an OpenAI-compatible endpoint gets one.
if [[ "$sample" == openai-agents-* ]]; then
  model=(AWS_BEARER_TOKEN_BEDROCK=check OPENAI_BASE_URL="http://127.0.0.1:$model_port/v1")
else
  model=()
fi

if [[ -f "$sample/pyproject.toml" ]]; then
  start=("$PWD/$sample/.venv/bin/python" main.py)
else
  # The binary itself: a version manager's shim would look for its settings in
  # the HOME the sample runs with, which is not the caller's.
  start=("$(node -p process.execPath)" src/main.ts)
fi

work="$(mktemp -d)"
trap 'kill $(jobs -p) 2>/dev/null || true; wait; rm -rf "$work"' EXIT

llmock --port "$model_port" --fixtures check/model.json \
  --strict --validate-on-load --log-level warn &
node check/relay.mjs "$relay_port" "$model_port" &

# The sample runs without the caller's environment, so that it has no
# credentials to reach a real model. Bedrock's runtime goes to the relay, and
# an OpenAI-compatible endpoint straight to aimock. LiteLLM reads Bedrock's
# endpoint from a name of its own.
(
  cd "$sample"
  exec env -i PATH="$PATH" HOME="$work" HOST=127.0.0.1 \
    AWS_REGION=us-east-1 \
    AWS_ACCESS_KEY_ID=check AWS_SECRET_ACCESS_KEY=check \
    AWS_ENDPOINT_URL_BEDROCK_RUNTIME="http://127.0.0.1:$relay_port" \
    AWS_BEDROCK_RUNTIME_ENDPOINT="http://127.0.0.1:$relay_port" \
    AWS_MAX_ATTEMPTS=1 \
    "${model[@]}" "${start[@]}" >"$work/agent.log" 2>&1
) &
agent=$!

if ! curl --silent --fail --output /dev/null --retry 60 --retry-delay 1 \
  --retry-connrefused "http://127.0.0.1:$agent_port/ping"; then
  echo "$sample did not answer on port $agent_port:" >&2
  cat "$work/agent.log" >&2
  exit 1
fi
kill -0 "$agent"

if ! python check/converse.py "$agent_port"; then
  cat "$work/agent.log" >&2
  exit 1
fi
