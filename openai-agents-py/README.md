# OpenAI Agents SDK (Python)

An [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/) agent, served over AG-UI by [ag-ui-openai-agents](https://pypi.org/project/ag-ui-openai-agents/). Welt brings it to Slack, where it tells the time, hands over a file, and asks for approval before a risky action.

## Try It

You need [uv](https://docs.astral.sh/uv/) and a [Bedrock API key](https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys.html): the model runs on Amazon Bedrock through its OpenAI-compatible [`bedrock-mantle` endpoint](https://docs.aws.amazon.com/bedrock/latest/userguide/bedrock-mantle.html).

```sh
git clone https://github.com/iwamot/welt-samples.git
cd welt-samples/openai-agents-py
AWS_BEARER_TOKEN_BEDROCK='<your Bedrock API key>' uv run main.py
```

The agent listens on port 8080. Start Welt with its [Quick Start](https://github.com/iwamot/welt#quick-start), then mention the app in Slack:

- "What time is it?"
- "Give me a sample file"
- "Run a dangerous action: restart staging", then answer with the buttons

The model is `google.gemma-4-31b`, which is not in every region; `BEDROCK_REGION` selects the region, `us-east-1` unless your AWS configuration names one. Set `MODEL_ID` for another model the endpoint serves through the Responses API.

## Deploy

On AgentCore Runtime, set `HOST=0.0.0.0` and the runtime's protocol to `AGUI`, as in [Deploy AG-UI servers in AgentCore Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-agui.html).

The agent keeps no run that waits for approval: Welt sends the paused call back with the answer, signed by the agent. The signing secret lasts as long as the process, and an approval 15 minutes. For approvals that last a week, set `AG_UI_OPENAI_AGENTS_APPROVAL_SECRET` to a secret of at least 32 bytes, such as what `openssl rand -hex 32` prints, and name an S3 bucket in `SESSION_BUCKET` to record the approvals already answered. The agent needs `s3:PutObject` on its objects under `answered/`.
