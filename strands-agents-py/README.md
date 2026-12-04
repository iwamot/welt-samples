# Strands Agents (Python)

A [Strands Agents](https://strandsagents.com) agent, served over AG-UI by [ag-ui-strands](https://pypi.org/project/ag-ui-strands/). Welt brings it to Slack, where it tells the time, hands over a file, and asks for approval before a risky action.

## Try It

You need [uv](https://docs.astral.sh/uv/) and AWS credentials that can call a model on Amazon Bedrock; `aws login` works.

```sh
git clone https://github.com/iwamot/welt-samples.git
cd welt-samples/strands-agents-py
uv run main.py
```

The agent listens on port 8080. Start Welt with its [Quick Start](https://github.com/iwamot/welt#quick-start), then mention the app in Slack:

- "What time is it?"
- "Give me a sample file"
- "Run a dangerous action: restart staging", then answer with the buttons

The model is `global.anthropic.claude-sonnet-4-6`. Set `MODEL_ID` for another, and `BEDROCK_REGION` for the region it runs in.

## Deploy

On AgentCore Runtime, set `HOST=0.0.0.0` and the runtime's protocol to `AGUI`, as in [Deploy AG-UI servers in AgentCore Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-agui.html).

A run that waits for approval is held in memory, and lost when the process exits or the Runtime recycles the session. To keep it, name an S3 bucket in `SESSION_BUCKET`. The agent needs `s3:ListBucket` on the bucket, and `s3:GetObject`, `s3:PutObject` and `s3:DeleteObject` on its objects under `session/`.
