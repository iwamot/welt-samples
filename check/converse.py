"""Talk to a running sample as Welt does, and fail where a reply falls short.

Usage: python check/converse.py PORT
"""

import json
import sys
from http.client import HTTPConnection
from uuid import uuid4

PORT = int(sys.argv[1])


def send(thread: str, **run: object) -> list[dict]:
    """Ask for a run in a thread, and give the events of its reply."""
    body = {
        "threadId": thread,
        "runId": uuid4().hex,
        "state": {},
        "messages": [],
        "tools": [],
        "context": [],
        "forwardedProps": {},
        **run,
    }
    connection = HTTPConnection("127.0.0.1", PORT, timeout=60)
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    connection.request("POST", "/invocations", json.dumps(body), headers)
    lines = connection.getresponse().read().decode().splitlines()
    return [json.loads(line[6:]) for line in lines if line.startswith("data: ")]


class Turn:
    """Send a message, on a thread of its own as Welt gives each turn."""

    def __init__(self, text: str) -> None:
        self.thread = f"check-{uuid4().hex}"
        self.sent = [{"id": uuid4().hex, "role": "user", "content": text}]
        self.events = send(self.thread, messages=self.sent)


def answer(turn: Turn, approved: bool) -> list[dict]:
    """Answer the approval a turn ended with.

    Welt sends the conversation again, and after it the messages of the run
    that stopped, as some agents resume from those alone.
    """
    asked = turn.events
    interrupts = (asked[-1].get("outcome") or {}).get("interrupts", [])
    check("asks for one approval", len(interrupts) == 1, asked)
    schema = interrupts[0].get("responseSchema")
    if schema is None:
        # Welt answers a question that declares no answer with its Approve
        # and Reject buttons, which send true and false.
        payload: object = approved
    else:
        check(
            "asks for a boolean",
            schema["properties"]["approved"]["type"] == "boolean",
            asked,
        )
        payload = {"approved": approved}
    response = {
        "interruptId": interrupts[0]["id"],
        "status": "resolved",
        "payload": payload,
    }
    snapshots = [e["messages"] for e in asked if e["type"] == "MESSAGES_SNAPSHOT"]
    sent = {m["id"] for m in turn.sent}
    held = [
        m
        for m in (snapshots[-1] if snapshots else [])
        if m["role"] in ("user", "assistant", "tool") and m["id"] not in sent
    ]
    return send(turn.thread, messages=turn.sent + held, resume=[response])


def result(events: list[dict]) -> str:
    """Give what the tools returned in a reply."""
    return "".join(e["content"] for e in events if e["type"] == "TOOL_CALL_RESULT")


def text(events: list[dict]) -> str:
    """Give the text of a reply."""
    kinds = ("TEXT_MESSAGE_CONTENT", "TEXT_MESSAGE_CHUNK")
    return "".join(e.get("delta") or "" for e in events if e["type"] in kinds)


def check(what: str, passed: bool, events: list[dict]) -> None:
    """Stop with the events if something is not as it should be."""
    if not passed:
        sys.exit(f"FAIL: {what}\n" + "\n".join(json.dumps(e) for e in events))
    print(f"ok: {what}")


reply = Turn("@alice: Hello").events
check("replies", text(reply) == "Hello.", reply)

reply = Turn("@alice: Give me a sample file").events
files = [e["value"]["name"] for e in reply if e.get("name") == "welt.file"]
check("hands over the file", files == ["sample.csv"], reply)
check("goes on after a tool", text(reply) == "Done.", reply)

reply = answer(Turn("@alice: Run a dangerous action"), approved=True)
check("runs an approved call", "Ran: restart staging" in result(reply), reply)
check("goes on after an approval", text(reply) == "Done.", reply)

reply = answer(Turn("@alice: Run a dangerous action"), approved=False)
check("does not run a rejected call", "Ran:" not in result(reply), reply)
check("goes on after a rejection", text(reply) == "Done.", reply)
