# Google ADK (Python)

A [Google Agent Development Kit (ADK)](https://google.github.io/adk-docs/) agent, served over AG-UI by [ag-ui-adk](https://pypi.org/project/ag-ui-adk/). Welt brings it to Slack, where it tells the time, hands over a file, and asks for approval before a risky action.

## Try It

You need [uv](https://docs.astral.sh/uv/) and AWS credentials that can call a model on Amazon Bedrock; `aws login` works.

```sh
git clone https://github.com/iwamot/welt-samples.git
cd welt-samples/google-adk-py
uv run main.py
```

The agent listens on port 8080. Start Welt with its [Quick Start](https://github.com/iwamot/welt#quick-start), then mention the app in Slack:

- "What time is it?"
- "Give me a sample file"
- "Run a dangerous action: restart staging", then answer with the buttons

The model is `global.anthropic.claude-sonnet-4-6`, called through [LiteLLM](https://docs.litellm.ai/docs/providers/bedrock). Set `MODEL_ID` for another, and `BEDROCK_REGION` for the region it runs in.

## Deploy

On AgentCore Runtime, set `HOST=0.0.0.0` and the runtime's protocol to `AGUI`, as in [Deploy AG-UI servers in AgentCore Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-agui.html).

A run that waits for approval is held in the ADK session, which is in memory, and lost when the process exits or the Runtime recycles the session. To keep it, pass `ADKAgent.from_app` a `session_service` that stores sessions in a database, such as ADK's `DatabaseSessionService`, which needs `google-adk[db]` and a driver for the database.
