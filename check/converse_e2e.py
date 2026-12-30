"""Talk to a running sample as Welt does, and fail where a reply falls short.

Usage: python check/converse_e2e.py PORT [ask FILE [SIZE] | resume FILE]

`ask` has a run stop for approval and writes it to FILE, SIZE characters long,
and `resume` answers it, from another process of the sample if it was started
again in between. Without either, holds a whole conversation.
"""

import json
import sys
from http.client import HTTPConnection
from pathlib import Path
from typing import NotRequired, Self, TypedDict
from uuid import uuid4

PORT = int(sys.argv[1])


class Schema(TypedDict):
    """What an approval may be answered with."""

    properties: dict[str, dict[str, str]]


class Interrupt(TypedDict):
    """An approval that a run stopped for."""

    id: str
    responseSchema: NotRequired[Schema | None]


class Outcome(TypedDict):
    """How a run ended."""

    interrupts: NotRequired[list[Interrupt]]


class Event(TypedDict):
    """What this check reads of an AG-UI event."""

    type: str
    name: NotRequired[str]
    value: NotRequired[dict[str, str]]
    content: NotRequired[str]
    delta: NotRequired[str | None]
    messages: NotRequired[list[dict[str, object]]]
    outcome: NotRequired[Outcome | None]


def send(thread: str, **run: object) -> list[Event]:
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

    @classmethod
    def read(cls, path: Path) -> Self:
        """Give a turn that was written to a file."""
        turn = cls.__new__(cls)
        vars(turn).update(json.loads(path.read_text()))
        return turn


def answer(turn: Turn, approved: bool) -> list[Event]:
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


def result(events: list[Event]) -> str:
    """Give what the tools returned in a reply."""
    return "".join(e["content"] for e in events if e["type"] == "TOOL_CALL_RESULT")


def text(events: list[Event]) -> str:
    """Give the text of a reply."""
    kinds = ("TEXT_MESSAGE_CONTENT", "TEXT_MESSAGE_CHUNK")
    return "".join(e.get("delta") or "" for e in events if e["type"] in kinds)


def check(what: str, passed: bool, events: list[Event]) -> None:
    """Stop with the events if something is not as it should be."""
    if not passed:
        sys.exit(f"FAIL: {what}\n" + "\n".join(json.dumps(e) for e in events))
    print(f"ok: {what}")


def converse() -> None:
    """Hold a conversation of every kind of turn."""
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


def ask(path: Path, size: int) -> None:
    """Have a run stop for approval, and write down the turn."""
    turn = Turn("@alice: Run a dangerous action".ljust(size, "."))
    path.write_text(json.dumps(vars(turn)))


def resume(path: Path) -> None:
    """Answer the turn that was written down, and then answer it again."""
    turn = Turn.read(path)
    reply = answer(turn, approved=True)
    check("resumes in another process", "Ran: restart staging" in result(reply), reply)
    check("goes on after resuming", text(reply) == "Done.", reply)
    reply = answer(turn, approved=True)
    check("does not run an approved call again", "Ran:" not in result(reply), reply)


match sys.argv[2:]:
    case []:
        converse()
    case ["ask", file, *size]:
        ask(Path(file), int(size[0]) if size else 0)
    case ["resume", file]:
        resume(Path(file))
    case _:
        sys.exit(__doc__)
