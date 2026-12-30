#!/bin/bash
# Check that a sample holds a conversation, with a scripted model.
# Usage: check/sample-e2e.sh <sample>
set -euo pipefail

cd "$(dirname "$0")/.."
sample="$1"
model_port=18080
relay_port=18081
store_port=18082
agent_port=8080

# Every sample listens on 8080, and the check must talk to none but its own
# agent and model.
for port in "$model_port" "$relay_port" "$store_port" "$agent_port"; do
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

# Where the sample keeps a run that waits for approval, as its README says, and
# how long to make that run: more than a DynamoDB item holds, where S3 takes it.
size=0
case "$sample" in
langgraph-py)
  store=(CHECKPOINT_TABLE=check CHECKPOINT_BUCKET=check)
  size=500000
  ;;
mastra) store=(MASTRA_TABLE=check) ;;
openai-agents-*)
  store=(SESSION_BUCKET=check AG_UI_OPENAI_AGENTS_APPROVAL_SECRET=check-check-check-check-check-check)
  ;;
strands-agents-*) store=(SESSION_BUCKET=check) ;;
*) store=() ;;
esac

work="$(mktemp -d)"
trap 'kill $(jobs -p) 2>/dev/null || true; wait; rm -rf "$work"' EXIT

# Wait for a server to answer, or show its log and stop.
await() {
  if ! curl --silent --fail --output /dev/null --retry 60 --retry-delay 1 \
    --retry-connrefused "$1"; then
    echo "$1 did not answer:" >&2
    cat "$2" >&2
    exit 1
  fi
}

# Start the sample, with the given settings on top.
#
# It runs without the caller's environment, so that it has no credentials to
# reach AWS. Bedrock's runtime goes to the relay, an OpenAI-compatible endpoint
# straight to aimock, and the rest of AWS to moto. LiteLLM reads Bedrock's
# endpoint from a name of its own.
start_sample() {
  (
    cd "$sample"
    exec env -i PATH="$PATH" HOME="$work" HOST=127.0.0.1 \
      AWS_REGION=us-east-1 \
      AWS_ACCESS_KEY_ID=check AWS_SECRET_ACCESS_KEY=check \
      AWS_ENDPOINT_URL="http://127.0.0.1:$store_port" \
      AWS_ENDPOINT_URL_BEDROCK_RUNTIME="http://127.0.0.1:$relay_port" \
      AWS_BEDROCK_RUNTIME_ENDPOINT="http://127.0.0.1:$relay_port" \
      AWS_MAX_ATTEMPTS=1 \
      "${model[@]}" "$@" "${start[@]}" >"$work/agent.log" 2>&1
  ) &
  agent=$!
  await "http://127.0.0.1:$agent_port/ping" "$work/agent.log"
  kill -0 "$agent"
}

stop_sample() {
  kill "$agent"
  wait "$agent" || true
}

converse() {
  if ! python check/converse_e2e.py "$agent_port" "$@"; then
    cat "$work/agent.log" >&2
    exit 1
  fi
}

# Create the bucket and the table named above, the table as the package of the
# sample documents it.
create_stores() {
  local url="http://127.0.0.1:$store_port/"
  curl --silent --show-error --fail --output /dev/null --request PUT "${url}check"
  if [[ -f "check/$sample.table.json" ]]; then
    # moto tells from these headers which service a request is for.
    curl --silent --show-error --fail --output /dev/null \
      --header 'X-Amz-Target: DynamoDB_20120810.CreateTable' \
      --header 'Authorization: AWS4-HMAC-SHA256 Credential=check/20260101/us-east-1/dynamodb/aws4_request' \
      --header 'Content-Type: application/x-amz-json-1.0' \
      --data "@check/$sample.table.json" "$url"
  fi
}

llmock --port "$model_port" --fixtures check/model.json \
  --strict --validate-on-load --log-level warn &
node check/relay.mjs "$relay_port" "$model_port" &

start_sample
converse
stop_sample

if ((${#store[@]})); then
  moto_server -H 127.0.0.1 -p "$store_port" >"$work/store.log" 2>&1 &
  await "http://127.0.0.1:$store_port/moto-api/" "$work/store.log"
  create_stores
  echo "$sample, with its runs kept:"
  start_sample "${store[@]}"
  converse
  converse ask "$work/turn.json" "$size"
  stop_sample
  start_sample "${store[@]}"
  converse resume "$work/turn.json"
  stop_sample
fi
