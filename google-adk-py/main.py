"""A small Google ADK agent that speaks AG-UI, for Welt to bring to Slack.

ag-ui-adk serves the agent over AG-UI, which Welt
(https://github.com/iwamot/welt) speaks. What is for Welt is the `welt.file`
event that puts a file in the Slack thread.

The model runs on Amazon Bedrock through LiteLLM.
"""

import os
from base64 import b64encode
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import uvicorn
from ag_ui.core import (
    BaseEvent,
    CustomEvent,
    EventType,
    RunAgentInput,
    ToolCallResultEvent,
    ToolCallStartEvent,
)
from ag_ui_adk import ADKAgent, add_adk_fastapi_endpoint
from fastapi import FastAPI
from google.adk.agents import LlmAgent
from google.adk.apps import App, ResumabilityConfig
from google.adk.models.lite_llm import LiteLlm
from google.adk.tools import ToolContext

_model_id = os.environ.get("MODEL_ID") or "global.anthropic.claude-sonnet-4-6"
_region = os.environ.get("BEDROCK_REGION") or None

# What the model is told about the thread it replies in. Welt puts each
# person's name in front of their message, and a model told nothing about it
# may start its own reply with a name too.
SYSTEM_PROMPT = (
    "You are a team assistant in Slack. "
    'Messages from people start with their name, like "@alice: ". '
    "Do not start your replies with a name."
)

SAMPLE_FILE = "fruit,count\napple,3\nbanana,5\n"


def current_time() -> str:
    """
    Get the current date and time.

    Returns:
        str: The current UTC time in ISO 8601 format.
    """
    return datetime.now(UTC).isoformat()


def create_sample_file() -> str:
    """
    Create a small sample CSV file, which the user is given.

    Returns:
        str: The file's content.
    """
    return SAMPLE_FILE


def sample_dangerous_action(action: str, tool_context: ToolContext) -> str:
    """
    Pretend to run a dangerous or irreversible action the user asked for.

    Args:
        action (str): The action to pretend to run.
        tool_context (ToolContext): The call, which ADK passes in.

    Returns:
        str: The outcome of the action.
    """
    confirmation = tool_context.tool_confirmation
    if confirmation is None:
        # Stops the run for approval, which Welt asks for with Approve and
        # Reject under the call's name and arguments; the tool is called
        # again with the answer.
        tool_context.request_confirmation()
        return "Waiting for approval."
    if not confirmation.confirmed:
        return "The action was not approved, so it was not run."
    return f"Ran: {action}. Completed successfully (simulated by this demo tool)."


class ExampleAgent(ADKAgent):
    """An agent that puts the files its tools make in the Slack thread."""

    async def run(
        self, input: RunAgentInput, *, trusted_guidance: bool = False
    ) -> AsyncGenerator[BaseEvent, None]:
        """
        Run a turn, and follow the result of `create_sample_file` with its file.

        AG-UI has no event for a file an agent hands over, so Welt reads one
        from a CUSTOM event of this name.

        Args:
            input (RunAgentInput): The run.
            trusted_guidance (bool): Passed on unchanged.

        Yields:
            BaseEvent: The run's AG-UI events, and the file's.
        """
        file_calls: set[str] = set()
        async for event in super().run(input, trusted_guidance=trusted_guidance):
            yield event
            if (
                isinstance(event, ToolCallStartEvent)
                and event.tool_call_name == "create_sample_file"
            ):
                file_calls.add(event.tool_call_id)
            elif (
                isinstance(event, ToolCallResultEvent)
                and event.tool_call_id in file_calls
            ):
                yield CustomEvent(
                    type=EventType.CUSTOM,
                    name="welt.file",
                    value={
                        "name": "sample.csv",
                        "bytes": b64encode(SAMPLE_FILE.encode()).decode(),
                    },
                )


agent = ExampleAgent.from_app(
    App(
        name="welt_example",
        root_agent=LlmAgent(
            name="welt_example",
            model=LiteLlm(model=f"bedrock/{_model_id}", aws_region_name=_region),
            instruction=SYSTEM_PROMPT,
            tools=[current_time, create_sample_file, sample_dangerous_action],
        ),
        # A run stopped for approval goes on from where it stopped.
        resumability_config=ResumabilityConfig(is_resumable=True),
    ),
    user_id="welt",
    # Without the outcome, a question reaches Welt as a run that just ended.
    emit_interrupt_outcome=True,
)

app = FastAPI()
add_adk_fastapi_endpoint(app, agent, "/invocations")


@app.get("/ping")
def ping() -> dict[str, str]:
    """
    Tell AgentCore Runtime that the agent is up.

    Returns:
        dict[str, str]: The status, in the wording Runtime reads.
    """
    return {"status": "Healthy"}


if __name__ == "__main__":
    # AgentCore Runtime reaches the container from outside it, on port 8080.
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=8080)
