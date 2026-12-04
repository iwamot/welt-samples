# Mastra (TypeScript)

A [Mastra](https://mastra.ai) agent, served over AG-UI by way of [@ag-ui/mastra](https://www.npmjs.com/package/@ag-ui/mastra). Welt brings it to Slack, where it tells the time, hands over a file, and asks for approval before a risky action.

## Try It

You need Node.js 24 or later, which runs TypeScript directly, [pnpm](https://pnpm.io), and AWS credentials that can call a model on Amazon Bedrock.

```sh
git clone https://github.com/iwamot/welt-samples.git
cd welt-samples/mastra
pnpm install
AWS_REGION='<region>' node src/main.ts
```

The agent listens on port 8080. Start Welt with its [Quick Start](https://github.com/iwamot/welt#quick-start), then mention the app in Slack:

- "What time is it?"
- "Give me a sample file"
- "Run a dangerous action: restart staging", then answer with the buttons

The model is `global.anthropic.claude-sonnet-4-6`. Set `MODEL_ID` for another, and `BEDROCK_REGION` for the region it runs in, when it is not `AWS_REGION`.

## Deploy

On AgentCore Runtime, set `HOST=0.0.0.0` and the runtime's protocol to `AGUI`, as in [Deploy AG-UI servers in AgentCore Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-agui.html).

A run that waits for approval is held in memory, and lost when the process exits or the Runtime recycles the session. To keep it, name a DynamoDB table in `MASTRA_TABLE`, set up as [@mastra/dynamodb](https://mastra.ai/integrations/databases/dynamodb) describes. An item holds up to 400 KB, so in a long thread or one with files, asking for approval can fail.
