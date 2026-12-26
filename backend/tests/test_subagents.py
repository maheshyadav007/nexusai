"""Subagents and long-running tasks (SUBAGENTS_RESEARCH_MESSAGES_PLAN A1-A3, A5-A8), with a
scripted model: an agent gives work to itself as parallel child sessions in a pool of their own,
and a long task plans, checkpoints, pauses, survives a restart, continues with a steering note in a
fresh run, waits for its daily budget and carries on the next day."""

import json
import re
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import cards, gateway, team
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall, Usage

LONG = re.compile(r"Task (\d+) from [^\n]*, long-running\.")
SUB = re.compile(r"Task (\d+) from your lead")
REPORTED = re.compile(r"reported task (\d+)")
Reply = list[Any]
Handler = Callable[[ModelRequest, str], Reply]


def text_of(request: ModelRequest) -> str:
    return "\n".join(message.text for message in request.messages)


class Script:
    """Answers by who is speaking: the lead in a chat, a subagent, or a long task's own runs."""

    name = "script"

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.requests: list[tuple[str, ModelRequest, str]] = []
        self.handlers: dict[str, Handler] = {}
        # Subagents wait here while set, so a test can see how many run at once.
        self.gate: threading.Event | None = None
        self.arrived = 0
        self.tokens = 0

    def kind(self, request: ModelRequest) -> str:
        if "Your lead gave you this task" in request.instructions:
            return "sub"
        if LONG.search(text_of(request)):
            return "long"
        return "lead"

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        kind = self.kind(request)
        with self.lock:
            self.requests.append((kind, request, threading.current_thread().name))
        if kind == "sub" and self.gate is not None:
            with self.lock:
                self.arrived += 1
            assert self.gate.wait(15), "the test never opened the gate"
        last = request.messages[-1]
        handler = self.handlers.get(kind)
        reply = handler(request, last.role) if handler else []
        yield from reply or [TextChunk("ok")]
        if self.tokens:
            yield Usage(input_tokens=self.tokens, output_tokens=0)

    def of(self, kind: str) -> list[ModelRequest]:
        return [request for k, request, _ in self.requests if k == kind]


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Script:
    fake = Script()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "script-model"))
    return fake


def quick(config: Config, **team_values: Any) -> Config:
    return replace(
        config,
        agent=replace(config.agent, triage_retry_seconds=0.1),
        team=replace(config.team, assign_wait_seconds=0, **team_values),
    )


def app(config: Config) -> TestClient:
    return TestClient(create_app(config), base_url="http://127.0.0.1:4100")


QUERIES = {"team.tasks", "team.task", "session.get", "notifications.list", "jobs.list"}


def post(client: TestClient, name: str, body: dict[str, Any] | None = None) -> Any:
    kind = "queries" if name in QUERIES else "commands"
    response = client.post(f"/api/{kind}/{name}", json=body or {})
    assert response.status_code == 200, response.text
    return response.json()


def wait(check: Callable[[], Any], what: str, seconds: float = 60) -> Any:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(0.02)
    raise AssertionError(f"Timed out waiting for {what}")


def chat(client: TestClient, session: str, text: str) -> None:
    with client.stream(
        "POST", "/api/sessions/chat", json={"id": session, "text": text}
    ) as response:
        assert response.status_code == 200, response.read()
        list(response.iter_lines())


def rows() -> list[Any]:
    return agent.current().db.fetch_all("SELECT * FROM team_tasks ORDER BY id")


def row(task: int) -> Any:
    return agent.current().db.fetch_all("SELECT * FROM team_tasks WHERE id = ?", (task,))[0]


def idle(session: str) -> bool:
    return agent.current().active_turn(session) is None


def report_own_task(request: ModelRequest, role: str) -> Reply:
    """A subagent reports the task it was given, then stops."""
    if role == "tool":
        return [TextChunk("Reported.")]
    task = int(SUB.search(text_of(request)).group(1))  # type: ignore[union-attr]
    return [
        ToolCall(
            f"r{task}",
            "team_close",
            {"task": task, "action": "report", "outcome": f"Part {task} done.", "evidence": []},
        )
    ]


def verify_reports(request: ModelRequest, role: str) -> Reply | None:
    """A giver woken by a report verifies it."""
    if role == "tool":
        return [TextChunk("Checked.")]
    found = REPORTED.search(request.messages[-1].text)
    if found:
        task = int(found.group(1))
        return [ToolCall(f"v{task}", "team_close", {"task": task, "action": "verify"})]
    return None


# Subagents


def test_subagents_run_in_parallel_in_their_own_pool(config: Config, script: Script) -> None:
    """Four parts given at once run side by side as child sessions; past the subagent pool the
    next waits in line; the lead still answers the person meanwhile; reports come back."""
    settings = quick(config)
    # One chat slot: the lead can answer another chat while three subagents run only if they
    # don't take chat slots.
    settings = replace(
        settings, agent=replace(settings.agent, max_running_subagents=3, max_running_sessions=1)
    )
    script.gate = threading.Event()

    def lead(request: ModelRequest, role: str) -> Reply:
        checked = verify_reports(request, role)
        if checked is not None:
            return checked
        if "Split this" in request.messages[-1].text:
            return [
                ToolCall(f"a{n}", "team_assign", {"to": "@posty", "objective": f"Part {n}"})
                for n in range(1, 5)
            ]
        return [TextChunk("Here.")]

    script.handlers = {"lead": lead, "sub": report_own_task}
    with app(settings) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Split this into 4 parts")
        assert len(rows()) == 4 and all(r["subagent"] and r["owner"] == "session" for r in rows())
        wait(lambda: script.arrived == 3, "three subagents to run at once")
        time.sleep(0.3)
        assert script.arrived == 3
        assert sorted(r["state"] for r in rows()) == ["queued", "working", "working", "working"]
        # The lead isn't held up: another chat gets its answer while the subagents work.
        other = post(client, "session.create")["id"]
        chat(client, other, "Anything new?")
        assert script.of("lead")[-1].messages[-1].text.endswith("Anything new?")
        script.gate.set()
        wait(lambda: all(r["state"] == "verified" for r in rows()), "every part verified")
        db = agent.current().db
        for task in rows():
            child = db.fetch_all(
                "SELECT * FROM agent_sessions WHERE id = ?", (task["owner_session"],)
            )[0]
            # A child session of the chat that gave it, titled from its objective.
            assert child["parent_session"] == session
            assert child["title"] == task["objective"]
        listed = post(client, "session.get", {"id": rows()[0]["owner_session"]})
        assert listed["session"]["parent_session"] == session


def test_a_subagent_gets_its_own_context_and_no_one_to_ask(config: Config, script: Script) -> None:
    """Same agent file and skills, without the person's own layers, told it's a subagent, and
    without ask_user since nobody answers it."""
    seen: dict[str, Any] = {}

    def sub(request: ModelRequest, role: str) -> Reply:
        seen.setdefault("request", request)
        return report_own_task(request, role)

    def lead(request: ModelRequest, role: str) -> Reply:
        checked = verify_reports(request, role)
        if checked is not None:
            return checked
        if "Look into" in request.messages[-1].text:
            return [ToolCall("a", "team_assign", {"to": "@posty", "objective": "Look into X"})]
        return [TextChunk("ok")]

    script.handlers = {"lead": lead, "sub": sub}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Look into X")
        wait(lambda: "request" in seen, "the subagent's first call")
        request = seen["request"]
        assert "Your lead gave you this task" in request.instructions
        for layer in ("About the person", "Memory", "Your day"):
            assert f"\n{layer}\n" not in f"\n{request.instructions}\n"
        offered = {tool.name for tool in request.tools}
        assert "ask_user" not in offered and "team_close" in offered
        assert "update_plan" in offered and "save_checkpoint" in offered
        wait(lambda: rows()[0]["state"] == "verified", "the report verified")


def test_five_parts_at_once_are_all_given(config: Config, script: Script) -> None:
    """No count limit since 2026-12-14: parts past the pool wait their turn, none is refused."""
    told: list[str] = []

    def sub(request: ModelRequest, role: str) -> Reply:
        if role == "tool" and "team_close" in str(request.messages[-2].tool_calls):
            return [TextChunk("Reported.")]
        return report_own_task(request, "user")

    def lead(request: ModelRequest, role: str) -> Reply:
        if role == "tool":
            last_user = max(i for i, m in enumerate(request.messages) if m.role == "user")
            told.extend(m.text for m in request.messages[last_user:] if m.role == "tool")
            return [TextChunk("ok")]
        if REPORTED.search(request.messages[-1].text):
            return verify_reports(request, role) or []
        return [
            ToolCall(f"f{n}", "team_assign", {"to": "@posty", "objective": f"Five {n}"})
            for n in range(5)
        ]

    script.handlers = {"lead": lead, "sub": sub}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Five at once")
        wait(lambda: len(rows()) == 5, "five tasks")
        assert not any(t.startswith("Not done") for t in told)


def test_without_subagents_on_its_card_an_agent_does_its_own_work(
    config: Config, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = cards.card

    def no_subagents(db: Any, agent_id: str) -> Any:
        found = real(db, agent_id)
        return replace(found, subagents=False) if found is not None else None

    monkeypatch.setattr(cards, "card", no_subagents)
    told: list[str] = []

    def lead(request: ModelRequest, role: str) -> Reply:
        if role == "tool":
            told.append(request.messages[-1].text)
            return [TextChunk("ok")]
        return [ToolCall("a", "team_assign", {"to": "@posty", "objective": "Mine"})]

    script.handlers = {"lead": lead}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Go")
        assert "do this yourself" in told[-1] and not rows()


# Long-running tasks


def long_task_handlers(script: Script, state: dict[str, Any]) -> None:
    """The lead gives a long task to itself; the task plans, starts 4 subagents and waits; each
    report wakes it in a fresh run that verifies it; told to finish, it reports."""

    def lead(request: ModelRequest, role: str) -> Reply:
        checked = verify_reports(request, role)
        if checked is not None:
            return checked
        if request.messages[-1].text.startswith("Research") and role != "tool":
            return [
                ToolCall(
                    "long",
                    "team_assign",
                    {
                        "to": "@posty",
                        "objective": "Research KV cache eviction",
                        "long_running": True,
                        "daily_budget_tokens": 50000,
                    },
                )
            ]
        return [TextChunk("Started; I'll tell you when it reports.")]

    def long(request: ModelRequest, role: str) -> Reply:
        text = text_of(request)
        state.setdefault("long_requests", []).append(request)
        task = int(LONG.search(text).group(1))  # type: ignore[union-attr]
        if role == "tool":
            return [TextChunk("Waiting for the parts.")]
        reported = REPORTED.search(request.messages[-1].text)
        if reported:
            part = int(reported.group(1))
            return [ToolCall(f"v{part}", "team_close", {"task": part, "action": "verify"})]
        if state.get("finish"):
            return [
                ToolCall(
                    "done",
                    "team_close",
                    {
                        "task": task,
                        "action": "report",
                        "outcome": "Eviction compared.",
                        "evidence": [],
                    },
                )
            ]
        if "Plan: none yet" in text:
            steps = [{"text": f"Part {n}", "state": "pending"} for n in range(1, 5)]
            return [
                ToolCall("plan", "update_plan", {"steps": steps}),
                *[
                    ToolCall(f"p{n}", "team_assign", {"to": "@posty", "objective": f"Part {n}"})
                    for n in range(1, 5)
                ],
                ToolCall(
                    "cp",
                    "save_checkpoint",
                    {"summary": "Started 4 parts.", "next_steps": ["Compare the parts"]},
                ),
            ]
        return [TextChunk("Carrying on.")]

    script.handlers = {"lead": lead, "long": long, "sub": report_own_task}


def test_a_run_that_just_ended_leaves_the_next_reports_run_its_task(
    config: Config, script: Script
) -> None:
    """The next report's run could start while the one before was still closing, which then set
    the task aside: the new run ended at once and the subagent's report was lost."""
    long_task_handlers(script, {})
    script.gate = threading.Event()
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Research KV cache eviction, 4 in parallel")
        long = wait(lambda: [r for r in rows() if r["long_running"]], "the long task")[0]["id"]
        wait(lambda: row(long)["state"] == "waiting_event", "its subagents")
        ended, chat_of = row(long)["owner_turn"], row(long)["owner_session"]
        db = agent.current().db
        with db.transaction() as tx:
            newer = tx.execute(
                "INSERT INTO agent_turns (session, text, created, closed) VALUES (?, 'r', ?, 0)",
                (chat_of, row(long)["updated"]),
            ).lastrowid
            tx.execute(
                "UPDATE team_tasks SET state = 'working', held = NULL, owner_turn = ? WHERE id = ?",
                (newer, long),
            )
        team.after_run(agent.current().ctx, chat_of, ended, "Done.", None)
        assert row(long)["state"] == "working"
        # Its own end sets it aside, as before.
        with db.transaction() as tx:
            tx.execute("UPDATE agent_turns SET closed = 1 WHERE id = ?", (newer,))
        team.after_run(agent.current().ctx, chat_of, newer, "Done.", None)
        assert row(long)["state"] == "waiting_event"
        script.gate.set()


def test_a_long_task_runs_for_days_within_its_budget(
    config: Config, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    state: dict[str, Any] = {}
    long_task_handlers(script, state)
    settings = quick(config)
    with app(settings) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Research KV cache eviction, 4 in parallel")
        long = wait(lambda: [r for r in rows() if r["long_running"]], "the long task")[0]
        assert long["owner"] == long["assigner"] == "session" and not long["subagent"]
        assert long["due"] is None and long["daily_budget_tokens"] == 50000
        # It plans, starts 4 subagents (under its own chat), and they report and are verified.
        wait(lambda: len(rows()) == 5, "four parts")
        parts = [r for r in rows() if r["parent"] == long["id"]]
        assert len(parts) == 4 and all(r["subagent"] for r in parts)
        wait(lambda: all(row(r["id"])["state"] == "verified" for r in parts), "parts verified")
        held = row(long["id"])
        owner_session = held["owner_session"]
        db = agent.current().db
        assert (
            db.fetch_all(
                "SELECT parent_session FROM agent_sessions WHERE id = ?", (owner_session,)
            )[0]["parent_session"]
            == session
        )
        assert all(
            db.fetch_all(
                "SELECT parent_session FROM agent_sessions WHERE id = ?",
                (row(r["id"])["owner_session"],),
            )[0]["parent_session"]
            == owner_session
            for r in parts
        )
        plan = json.loads(held["plan"])
        assert [step["text"] for step in plan] == ["Part 1", "Part 2", "Part 3", "Part 4"]
        assert json.loads(held["checkpoint"])["summary"]
        # It shows as a job with its plan's progress.
        jobs = post(client, "jobs.list")["jobs"]
        assert any(j["id"] == f"task-{long['id']}" and j["kind"] == "task" for j in jobs)
        wait(lambda: idle(owner_session), "the long task's run to end")
        wait(lambda: row(long["id"])["state"] in {"working", "blocked"}, "settled")
        # The person pauses it.
        post(client, "team.pause", {"id": long["id"]})
        assert row(long["id"])["state"] == "paused" and row(long["id"])["held"] == "person"
        shown = post(client, "team.task", {"id": long["id"]})["task"]
        assert shown["held_because"] == "Paused by you." and shown["plan"]
    # The app restarts: still paused, nothing runs.
    calls_before = len(script.of("long")) + len(script.of("sub"))
    with app(settings) as client:
        time.sleep(0.5)
        assert row(long["id"])["state"] == "paused"
        # The lead may finish telling the person; the task and its subagents don't run.
        assert len(script.of("long")) + len(script.of("sub")) == calls_before
        # Continued with a steering note: a fresh run from its plan and checkpoint.
        script.tokens = 60000  # each call now costs more than today's budget
        earlier = len(state["long_requests"])
        post(client, "team.continue", {"id": long["id"], "note": "Focus on eviction by recency"})
        wait(lambda: row(long["id"])["state"] == "waiting_budget", "today's budget used")
        fresh = state["long_requests"][earlier]
        told = text_of(fresh)
        assert "Focus on eviction by recency" in told
        assert "Plan:" in told and "Started 4 parts." in told
        # Only this run's message and its task: none of the earlier runs' messages.
        assert all(message.role == "user" for message in fresh.messages)
        assert sum("Continue task" in m.text for m in fresh.messages) == 1
        assert row(long["id"])["held"] == "budget_day"
        # Stored by its listener just after the change, so waited for.
        budget_notes = wait(
            lambda: [
                n
                for n in post(client, "notifications.list")["items"]
                if "today's budget" in n["title"]
            ],
            "the budget notification",
        )
        assert len(budget_notes) == 1
        # Asking again today changes nothing and tells no one twice.
        refused = client.post("/api/commands/team.continue", json={"id": long["id"]})
        assert refused.status_code == 409
        time.sleep(0.3)
        assert (
            len(
                [
                    n
                    for n in post(client, "notifications.list")["items"]
                    if "today's budget" in n["title"]
                ]
            )
            == 1
        )
        # The next day it carries on by itself, and finishes.
        script.tokens = 0
        state["finish"] = True
        tomorrow = team._now() + timedelta(days=1)
        monkeypatch.setattr(team, "_now", lambda: tomorrow)
        agent._triggers.wake.set()  # type: ignore[union-attr]
        wait(lambda: row(long["id"])["state"] == "verified", "the long task verified")
        spent = post(client, "team.task", {"id": long["id"]})["task"]
        # Spend rolls up over its subagents.
        assert spent["tokens_used"] >= 60000


def test_pausing_a_long_task_holds_its_subagents_and_stop_ends_the_tree(
    config: Config, script: Script
) -> None:
    state: dict[str, Any] = {}
    long_task_handlers(script, state)
    script.gate = threading.Event()
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Research KV cache eviction, 4 in parallel")
        wait(lambda: script.arrived == 4, "four subagents running at once")
        long = next(r for r in rows() if r["long_running"])
        post(client, "team.pause", {"id": long["id"]})
        parts = [r for r in rows() if r["parent"] == long["id"]]
        assert all(row(r["id"])["state"] == "paused" for r in parts)
        assert all(row(r["id"])["held"] == "ancestor" for r in parts)
        script.gate.set()
        # Each finishes the step it was on, then stops: nothing is reported while paused.
        wait(lambda: all(idle(r["owner_session"]) for r in parts), "subagent runs to stop")
        assert all(row(r["id"])["state"] == "paused" for r in parts)
        post(client, "team.resume", {"id": long["id"]})
        assert all(row(r["id"])["state"] == "working" for r in parts)
        script.gate = threading.Event()
        script.arrived = 0
        wait(lambda: script.arrived >= 1, "a subagent to carry on")
        post(client, "team.cancel", {"id": long["id"]})
        script.gate.set()
        assert row(long["id"])["state"] == "canceled"
        assert all(row(r["id"])["state"] == "canceled" for r in parts)


def test_a_long_task_survives_a_restart_while_waiting_for_its_subagents(
    config: Config, script: Script
) -> None:
    """Its run ends with subagents still working: it waits for them, not counted as ended
    without a report, and an expired lease keeps its chat."""
    state: dict[str, Any] = {}
    long_task_handlers(script, state)
    script.gate = threading.Event()
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Research KV cache eviction, 4 in parallel")
        wait(lambda: script.arrived == 4, "subagents running")
        long = next(r for r in rows() if r["long_running"])
        wait(lambda: row(long["id"])["state"] == "waiting_event", "waiting for its subagents")
        assert row(long["id"])["held"] == "subagents" and row(long["id"])["failure"] is None
        own_chat = row(long["id"])["owner_session"]
        shown = post(client, "team.task", {"id": long["id"]})["task"]
        assert shown["held_because"] == "Waiting for its subagents to report."
        script.gate.set()
        wait(lambda: all(r["state"] == "verified" for r in rows() if r["subagent"]), "parts done")
        # Their reports woke it in its own chat: the same one, not a new one.
        assert row(long["id"])["owner_session"] == own_chat


def test_whoever_checks_a_long_task_sees_its_plan_and_its_parts_and_can_send_it_on(
    config: Config, script: Script
) -> None:
    """Found on the real model (2026-12-06): the lead sent a long task back because its report
    didn't show the plan or the work handed out. The checker now sees both, the contract names
    the agent's own handle for subagents, and continuing a reported long task sends it back to
    work with the note."""
    state: dict[str, Any] = {}
    long_task_handlers(script, state)
    checked: list[str] = []
    lead = script.handlers["lead"]

    def lead_that_keeps_reports(request: ModelRequest, role: str) -> Reply:
        if role != "tool" and "reported task" in request.messages[-1].text:
            checked.append(text_of(request))
            return [TextChunk("Looks right.")]  # Not verified yet: the person adds a note.
        return lead(request, role)

    script.handlers["lead"] = lead_that_keeps_reports
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Research KV cache eviction, 4 in parallel")
        long = wait(lambda: [r for r in rows() if r["long_running"]], "the long task")[0]
        first = wait(lambda: state.get("long_requests"), "its first run")[0]
        assert "team_assign to yourself (@posty)" in text_of(first)
        # All four exist and are verified (not true of none yet): only then is it told to finish.
        wait(
            lambda: (
                len([r for r in rows() if r["subagent"]]) == 4
                and all(row(r["id"])["state"] == "verified" for r in rows() if r["subagent"])
            ),
            "parts",
        )
        state["finish"] = True
        post(client, "team.continue", {"id": long["id"], "note": "Wrap it up."})
        wait(lambda: checked, "the lead woken with the report")
        report = checked[-1]
        assert "Plan:" in report and "[ ] Part 1" in report
        assert "Handed out:" in report and "to a subagent (verified)" in report
        wait(lambda: idle(session), "the lead's run to end")
        assert row(long["id"])["state"] == "reported"
        post(client, "team.continue", {"id": long["id"], "note": "Add a line on recency."})
        assert row(long["id"])["state"] in {"working", "reported"}
        wait(lambda: len(checked) >= 2, "the redone report")
        notes = post(client, "team.task", {"id": long["id"]})["messages"]
        assert any(m["kind"] == "note" and m["text"] == "Add a line on recency." for m in notes)


def test_a_subagents_chat_title_is_cut_at_a_word() -> None:
    """Seen live (2026-12-06): titles cut at 60 characters ended mid-word ("why winter sui")."""
    long_line = (
        "Part 4: Write exactly one sentence explaining why winter suits a release for most teams"
    )
    title = team.short_title(long_line + "\nmore detail")
    assert title.endswith("…") and len(title) <= team.TITLE_MOST + 1
    assert long_line.startswith(title.removesuffix("…")) and not title.removesuffix("…").endswith(
        " "
    )
    assert team.short_title("Part 1\nsecond line") == "Part 1"


def test_a_long_task_over_its_whole_budget_waits_until_the_person_raises_it(
    config: Config, script: Script
) -> None:
    state: dict[str, Any] = {}
    long_task_handlers(script, state)
    lead = script.handlers["lead"]

    def small_budget(request: ModelRequest, role: str) -> Reply:
        reply = lead(request, role)
        for call in reply:
            if isinstance(call, ToolCall) and call.arguments.get("long_running"):
                call.arguments = {**call.arguments, "budget_tokens": 50000}
                call.arguments.pop("daily_budget_tokens", None)
        return reply

    script.handlers["lead"] = small_budget
    script.tokens = 60000
    with app(quick(config)) as client:
        # Only the person can make a budget this small: their usual one for long tasks.
        post(
            client,
            "budgets.save",
            {**client.post("/api/queries/budgets.get").json(), "long_task_tokens": 50000},
        )
        session = post(client, "session.create")["id"]
        chat(client, session, "Research KV cache eviction, 4 in parallel")
        long = wait(lambda: [r for r in rows() if r["long_running"]], "the long task")[0]
        wait(lambda: row(long["id"])["state"] == "waiting_budget", "its whole budget used")
        assert row(long["id"])["held"] == "budget_tree"
        shown = post(client, "team.task", {"id": long["id"]})["task"]
        assert shown["held_because"].startswith("It used its whole budget")
        # Nothing it handed out runs meanwhile.
        assert all(
            r["state"] in {"paused", "canceled", "verified"}
            for r in rows()
            if r["parent"] == long["id"]
        )
        refused = client.post("/api/commands/team.continue", json={"id": long["id"]})
        assert refused.status_code == 409
        # Only the person raises it; then it carries on.
        script.tokens = 0
        state["finish"] = True
        post(client, "team.continue", {"id": long["id"], "budget_tokens": 1000000})
        wait(
            lambda: row(long["id"])["state"] in {"reported", "verified"}, "carried on and reported"
        )


def test_a_lost_run_of_a_long_task_carries_on_in_its_own_chat(
    config: Config, script: Script
) -> None:
    """After a crash its run is gone: once the lease runs out it wakes again in the same chat, from
    its checkpoint, not in line for a new one."""
    state: dict[str, Any] = {}
    long_task_handlers(script, state)
    script.gate = threading.Event()
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Research KV cache eviction, 4 in parallel")
        long = wait(lambda: [r for r in rows() if r["long_running"]], "the long task")[0]
        wait(lambda: row(long["id"])["state"] == "waiting_event", "its first run over")
        own_chat = row(long["id"])["owner_session"]
        runs = len(state["long_requests"])
        db = agent.current().db
        with db.transaction() as tx:
            # As if its run were lost mid-way: working, no run, lease long gone.
            tx.execute(
                "UPDATE team_tasks SET state = 'working', held = NULL, wake = NULL,"
                " lease_until = '2000-01-01T00:00:00+00:00' WHERE id = ?",
                (long["id"],),
            )
        agent._triggers.wake.set()  # type: ignore[union-attr]
        wait(lambda: len(state["long_requests"]) > runs, "a fresh run")
        assert row(long["id"])["owner_session"] == own_chat
        assert "Continue task" in text_of(state["long_requests"][runs])
        script.gate.set()
