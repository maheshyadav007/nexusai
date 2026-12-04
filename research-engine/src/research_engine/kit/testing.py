"""A fake harness for testing the kit and adapters: sessions are queued when opened and played
by scripted agents that call the research MCP server exactly as a real session would
(tools/call messages, task and token from the brief). No threads: `play()` runs them."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from research_engine.contracts.common import Cost
from research_engine.kit.mcp import ResearchMcp
from research_engine.kit.port import QuotaError, SessionBrief
from research_engine.testing import CORPUS


@dataclass
class Session:
    id: str
    brief: SessionBrief
    title: str
    messages: list[str] = field(default_factory=list)
    stopped: bool = False
    ended: bool = False
    turns: int = 0


class McpClient:
    """Calls the server through JSON-RPC, like a harness's MCP client."""

    def __init__(self, mcp: ResearchMcp) -> None:
        self.mcp = mcp
        self.n = 0
        self.calls: list[tuple[str, dict[str, Any], str, bool]] = []

    def call(self, name: str, **args: Any) -> tuple[str, bool]:
        self.n += 1
        msg = {
            "jsonrpc": "2.0",
            "id": self.n,
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        }
        reply = self.mcp.handle(json.loads(json.dumps(msg)))
        assert reply is not None and "result" in reply, reply
        text = reply["result"]["content"][0]["text"]
        err = bool(reply["result"]["isError"])
        self.calls.append((name, args, text, err))
        return text, err


Agent = Callable[[McpClient, Session], None]
"""Plays one session: reads the brief, calls tools, maybe submits."""


def handle(text: str) -> tuple[str, str]:
    task = re.search(r"^task: (\S+)$", text, re.M)
    token = re.search(r"^token: (\S+)$", text, re.M)
    assert task and token, "no task handle in the brief"
    return task.group(1), token.group(1)


def good_agent(c: McpClient, s: Session) -> None:
    """Does the task properly: reads the book, keeps its plan, reads a source, submits."""
    task, token = handle(s.brief.prompt)
    book, _ = c.call("research_read_book", task=task, token=token)
    steps = [
        {"content": "Read what the book knows", "status": "completed", "note": "read it"},
        {"content": "Do the task", "status": "in_progress"},
        {"content": "Submit", "status": "pending"},
    ]
    c.call("research_update_plan", task=task, token=token, steps=steps)
    kind = s.brief.kind
    result: dict[str, Any] = {"status": "done", "summary": f"{kind} done.", "reason": "r"}
    ratings = {"novelty": 0.8, "fit": 0.8, "feasibility": 0.7, "patentability": 0.8}
    if kind == "plan":
        result["proposals"] = [
            {
                "title": "Wake-up signal sequence design",
                "question": "Can the LP-WUS sequence carry a sub-group id?",
                "why": "w",
            },
            {
                "title": "Paging early indication timing",
                "question": "Can PEI timing skip empty paging occasions?",
                "why": "w",
            },
        ]
        result["ratings"] = ratings
    elif kind == "consolidate":
        ids = re.findall(r"^- (\S+): ", book.split("## Finished directions", 1)[-1], re.M)
        result["consolidation"] = {
            "ranking": [{"node_id": i, "why": "good", "score": 0.6} for i in ids]
        }
        result["proposals"] = [
            {
                "title": "Network-side paging prediction",
                "question": "Can the network predict empty paging occasions?",
                "why": "a gap",
            }
        ]
    else:
        doc = CORPUS[sum(map(ord, s.brief.task_id)) % len(CORPUS)].id
        out, err = c.call("research_doc_read", task=task, token=token, id=doc)
        assert not err, out
        result["findings"] = [
            {
                "claim": f"{doc} says something new {s.brief.task_id}.",
                "cites": [doc],
                "confidence": "med",
            }
        ]
        result["ratings"] = ratings
    text, err = c.call("research_submit", task=task, token=token, result=result)
    assert not err, text


def halting_agent(c: McpClient, s: Session) -> None:
    """Starts, ticks a step, then stops without submitting (a crash, an error, a halt)."""
    task, token = handle(s.brief.prompt)
    c.call("research_read_book", task=task, token=token)
    c.call(
        "research_update_plan",
        task=task,
        token=token,
        steps=[
            {"content": "Read what the book knows", "status": "completed", "note": "done"},
            {"content": "Do the task", "status": "in_progress"},
            {"content": "Submit", "status": "pending"},
        ],
    )


class FakeHarness:
    """An `AgentPort` with `send` and `rename_session`. `agent_for(brief)` picks the agent."""

    def __init__(
        self, mcp: ResearchMcp, agent_for: Callable[[SessionBrief], Agent] | None = None
    ) -> None:
        self.client = McpClient(mcp)
        self.agent_for = agent_for or (lambda b: good_agent)
        self.sessions: dict[str, Session] = {}
        self.queue: list[str] = []
        self.quota_errors = 0
        """Raise QuotaError on the next this-many opens."""
        self.fail_opens = 0
        self.ended: Callable[[str, str], None] | None = None
        """Set to Orchestrator.session_ended to report sessions that stop."""

    def open_session(self, brief: SessionBrief) -> str:
        if self.quota_errors:
            self.quota_errors -= 1
            raise QuotaError("rate limited", retry_after=60)
        if self.fail_opens:
            self.fail_opens -= 1
            raise RuntimeError("the agent API is down")
        sid = f"s{len(self.sessions) + 1}"
        self.sessions[sid] = Session(sid, brief, brief.title, [brief.prompt])
        self.queue.append(sid)
        return sid

    def stop_session(self, session_id: str) -> None:
        if session_id in self.sessions:
            self.sessions[session_id].stopped = True

    def send(self, session_id: str, message: str) -> None:
        s = self.sessions[session_id]
        s.messages.append(message)
        s.ended = False
        self.queue.append(session_id)

    def rename_session(self, session_id: str, title: str) -> None:
        self.sessions[session_id].title = title

    def usage(self, session_id: str) -> Cost | None:
        """Each turn a session played costs 1000 tokens."""
        s = self.sessions.get(session_id)
        return Cost(tokens=1000 * max(1, s.turns)) if s else None

    def play(self, limit: int = 200) -> int:
        """Run queued sessions until none is left. Returns how many turns ran."""
        n = 0
        while self.queue and n < limit:
            sid = self.queue.pop(0)
            s = self.sessions[sid]
            if s.stopped:
                continue
            self.agent_for(s.brief)(self.client, s)
            s.turns += 1
            s.ended = True
            n += 1
            if self.ended is not None:
                self.ended(sid, "the session's turn ended")
        return n
