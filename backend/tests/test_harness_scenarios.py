"""Trying to break the harness with a scripted model: many tasks at once, runs that fail, are
stopped or paused mid-step, agents acting on tasks that aren't theirs, reports after a cancel,
reports racing each other, a restart mid-task, and subagents past the pool. Each checks that
what should be passed on is passed on, once, to the right side, with the reason."""

import re
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import cards, gateway, team
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall
from test_team import ASSIGN, SPEAKER, chat, post, wait

TASK = re.compile(r"Task (\d+) from")
REPORTED = re.compile(r"reported task (\d+)")
Handler = Callable[[ModelRequest], list[Any]]


class Boom(Exception):
    pass


class Script:
    """Answers by who speaks (lead, mail, subagent) with a function the test sets. A reply that
    holds an exception raises it, as a model server failing mid-run does."""

    name = "script"

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.handlers: dict[str, Handler] = {}
        self.seen: list[tuple[str, ModelRequest]] = []
        self.gates: dict[str, threading.Event] = {}
        self.arrived: dict[str, int] = {}

    def who(self, request: ModelRequest) -> str:
        if "Your lead gave you this task" in request.instructions:
            return "sub"
        found = SPEAKER.search(request.instructions)
        name = found.group(1) if found else "?"
        db = agent.current().db
        if name == cards.default(db).name:
            return "lead"
        if name == cards.name(db, "mail"):
            return "mail"
        return name

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        speaker = self.who(request)
        with self.lock:
            self.seen.append((speaker, request))
            self.arrived[speaker] = self.arrived.get(speaker, 0) + 1
        gate = self.gates.get(speaker)
        if gate is not None:
            assert gate.wait(15), "the test never opened the gate"
        handler = self.handlers.get(speaker)
        reply = handler(request) if handler else [TextChunk("ok")]
        for item in reply or [TextChunk("ok")]:
            if isinstance(item, Exception):
                raise item
            yield item

    def told(self, speaker: str) -> list[str]:
        return [r.messages[-1].text for s, r in self.seen if s == speaker]


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Script:
    fake = Script()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "script-model"))
    return fake


def quick(config: Config, **agent_values: Any) -> Config:
    return replace(
        config,
        agent=replace(config.agent, triage_retry_seconds=0.1, **agent_values),
        team=replace(config.team, assign_wait_seconds=0),
    )


def app(config: Config) -> TestClient:
    return TestClient(create_app(config), base_url="http://127.0.0.1:4100")


def tasks() -> list[Any]:
    return agent.current().db.fetch_all("SELECT * FROM team_tasks ORDER BY id")


def task(identifier: int) -> Any:
    return agent.current().db.fetch_all("SELECT * FROM team_tasks WHERE id = ?", (identifier,))[0]


def thread_kinds(identifier: int) -> list[str]:
    return [
        r["kind"]
        for r in agent.current().db.fetch_all(
            "SELECT kind FROM agent_channel WHERE task = ? ORDER BY id", (identifier,)
        )
    ]


def tool_result(request: ModelRequest) -> str:
    """Every tool result the run just got back, one call's after another."""
    trailing: list[str] = []
    for message in reversed(request.messages):
        if message.role != "tool":
            break
        trailing.insert(0, message.text)
    return "\n".join(trailing)


def is_tool(request: ModelRequest) -> bool:
    return request.messages[-1].role == "tool"


def contract_task(request: ModelRequest) -> int | None:
    found = TASK.search("\n".join(m.text for m in request.messages))
    return int(found.group(1)) if found else None


def report(identifier: int, outcome: str = "Done.") -> ToolCall:
    return ToolCall(
        f"r{identifier}",
        "team_close",
        {"task": identifier, "action": "report", "outcome": outcome, "evidence": []},
    )


def verify_reports(request: ModelRequest) -> list[Any] | None:
    found = sorted(set(REPORTED.findall(request.messages[-1].text)), key=int)
    if found and not is_tool(request):
        return [
            ToolCall(f"v{n}", "team_close", {"task": int(n), "action": "verify"}) for n in found
        ]
    return None


def mail_reports(request: ModelRequest) -> list[Any]:
    if is_tool(request):
        return [TextChunk("Reported.")]
    identifier = contract_task(request)
    assert identifier is not None
    return [report(identifier, f"Task {identifier} done.")]


def assigning(*objectives: str) -> Handler:
    """A lead that gives each objective to the mail agent in one reply, then verifies reports."""

    def lead(request: ModelRequest) -> list[Any]:
        checked = verify_reports(request)
        if checked is not None:
            return checked
        if is_tool(request):
            return [TextChunk("Handled.")]
        if request.messages[-1].text.startswith("Go"):
            return [
                ToolCall(f"a{n}", "team_assign", {**ASSIGN, "objective": text})
                for n, text in enumerate(objectives)
            ]
        return [TextChunk("ok")]

    return lead


# Many tasks at once


def test_many_tasks_in_one_run_each_reach_their_owner_and_come_back_verified(
    config: Config, script: Script
) -> None:
    script.handlers = {"lead": assigning("One", "Two", "Three", "Four"), "mail": mail_reports}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Go")
        wait(lambda: len(tasks()) == 4, "four tasks")
        wait(lambda: all(t["state"] == "verified" for t in tasks()), "all verified", 40)
        owners = {t["owner_session"] for t in tasks()}
        assert len(owners) == 4 and session not in owners
        for t in tasks():
            # Each thread: given, reported, verified, once each.
            assert thread_kinds(t["id"]) == ["assign", "report", "verify"], t["id"]
        # Every report reached the lead, and none twice.
        woken = "\n".join(script.told("lead"))
        for t in tasks():
            assert woken.count(f"reported task {t['id']}") == 1, woken


def test_more_tasks_than_a_run_may_give_are_refused_with_a_reason(
    config: Config, script: Script
) -> None:
    told: list[str] = []
    many = [f"Job {n}" for n in range(8)]

    def lead(request: ModelRequest) -> list[Any]:
        if is_tool(request):
            told.append(tool_result(request))
            return [TextChunk("ok")]
        return assigning(*many)(request)

    script.handlers = {"lead": lead, "mail": mail_reports}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Go")
        limit = config.team.assignments_per_run
        wait(lambda: told, "the tool results")
        assert len(tasks()) == limit
        # The same step gave out the rest and had some refused: the run isn't stopped as stuck,
        # and the model sees both what was given and why the rest wasn't.
        first = told[0]
        assert first.count(" given to ") == limit and first.count("Not done") == 8 - limit
        turn = agent.current().db.fetch_all(
            "SELECT failure FROM agent_turns WHERE session = ? ORDER BY id LIMIT 1", (session,)
        )[0]
        assert turn["failure"] is None


# Runs that fail, are stopped, or are paused


def test_a_run_that_fails_blocks_its_task_and_tells_the_giver_why(
    config: Config, script: Script
) -> None:
    script.handlers = {"lead": assigning("Fails"), "mail": lambda _: [Boom("server went away")]}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Go")
        wait(lambda: tasks() and tasks()[0]["state"] == "blocked", "blocked", 30)
        assert tasks()[0]["failure"] == "run_failed"
        woken = wait(
            lambda: [t for t in script.told("lead") if "blocked" in t], "the giver told", 30
        )
        assert team.FAILURES["run_failed"] in woken[0] or "failed" in woken[0]
        shown = post(client, "team.task", {"id": tasks()[0]["id"]})["task"]
        assert shown["state"] == "blocked"


def test_a_run_the_person_stops_blocks_its_task_and_tells_the_giver(
    config: Config, script: Script
) -> None:
    script.handlers = {
        "lead": assigning("Slow"),
        "mail": lambda r: (
            [TextChunk("still")] if is_tool(r) else [ToolCall("l", "list_mail_folders", {})]
        ),
    }
    script.gates["mail"] = threading.Event()
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Go")
        wait(lambda: script.arrived.get("mail"), "the owner's run")
        owner = tasks()[0]["owner_session"]
        post(client, "session.stop", {"id": owner})
        script.gates["mail"].set()
        wait(lambda: tasks()[0]["state"] == "blocked", "blocked", 30)
        wait(lambda: [t for t in script.told("lead") if "blocked" in t], "the giver told", 30)
        # Nothing reports for it afterwards.
        time.sleep(0.5)
        assert "report" not in thread_kinds(tasks()[0]["id"])


def test_a_task_paused_mid_run_stops_after_its_step_and_carries_on_when_resumed(
    config: Config, script: Script
) -> None:
    steps: list[str] = []

    def mail(request: ModelRequest) -> list[Any]:
        steps.append("step")
        if is_tool(request):
            identifier = contract_task(request)
            assert identifier is not None
            return [report(identifier)]
        return [ToolCall("l", "list_mail_folders", {})]

    script.handlers = {"lead": assigning("Pause me"), "mail": mail}
    script.gates["mail"] = threading.Event()
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Go")
        wait(lambda: script.arrived.get("mail"), "the owner's run")
        identifier = tasks()[0]["id"]
        post(client, "team.pause", {"id": identifier})
        script.gates["mail"].set()
        owner = tasks()[0]["owner_session"]
        wait(lambda: agent.current().active_turn(owner) is None, "the run to stop", 20)
        assert task(identifier)["state"] == "paused"
        assert "report" not in thread_kinds(identifier)
        # The giver isn't told it's blocked: it's paused.
        assert not [t for t in script.told("lead") if "blocked" in t]
        post(client, "team.resume", {"id": identifier})
        wait(lambda: task(identifier)["state"] == "verified", "carried on and verified", 30)


# Acting on tasks that aren't yours


def test_agents_cant_act_on_tasks_that_arent_theirs(config: Config, script: Script) -> None:
    results: list[str] = []

    def mail(request: ModelRequest) -> list[Any]:
        if is_tool(request):
            results.append(tool_result(request))
            return [TextChunk("ok")]
        identifier = contract_task(request)
        assert identifier is not None
        return [
            # Its own work can't be verified by itself.
            ToolCall("v", "team_close", {"task": identifier, "action": "verify"}),
            # A task that doesn't exist.
            ToolCall("x", "team_close", {"task": 999, "action": "report", "outcome": "x"}),
        ]

    def lead(request: ModelRequest) -> list[Any]:
        if is_tool(request):
            results.append(tool_result(request))
            return [TextChunk("ok")]
        if request.messages[-1].text.startswith("Go"):
            return [ToolCall("a", "team_assign", {**ASSIGN, "objective": "Mine"})]
        if "Report" in request.messages[-1].text:
            # The lead reports a task it gave, not one it owns.
            return [report(tasks()[0]["id"], "I did it myself")]
        return [TextChunk("ok")]

    script.handlers = {"lead": lead, "mail": mail}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Go")
        wait(lambda: len(results) >= 2, "the mail agent's refusals", 30)
        wait(lambda: agent.current().active_turn(session) is None, "the lead idle", 30)
        chat(client, session, "Report it yourself")
        wait(lambda: len(results) >= 3, "the lead's refusal", 30)
        identifier = tasks()[0]["id"]
        assert task(identifier)["state"] != "verified"
        assert "verify" not in thread_kinds(identifier)
        said = "\n".join(results)
        assert "someone else must check it" in said
        assert "Not done: there's no task 999" in said
        # Counted as a failure, like every other "Not done".
        status = agent.current().db.fetch_all(
            "SELECT status FROM tool_calls WHERE tool_call_id = 'x' AND tool = 'team_close'"
        )
        assert status and status[0]["status"] == "refused"
        assert "only the agent doing the task can report it" in said


def test_a_report_after_the_task_is_canceled_changes_nothing(
    config: Config, script: Script
) -> None:
    said: list[str] = []

    def mail(request: ModelRequest) -> list[Any]:
        if is_tool(request):
            said.append(tool_result(request))
            return [TextChunk("ok")]
        identifier = contract_task(request)
        assert identifier is not None
        return [report(identifier)]

    script.handlers = {"lead": assigning("Cancel me"), "mail": mail}
    script.gates["mail"] = threading.Event()
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Go")
        wait(lambda: script.arrived.get("mail"), "the owner's run")
        identifier = tasks()[0]["id"]
        post(client, "team.cancel", {"id": identifier})
        script.gates["mail"].set()
        owner = tasks()[0]["owner_session"]
        wait(lambda: agent.current().active_turn(owner) is None, "the run to end", 20)
        time.sleep(0.3)
        assert task(identifier)["state"] == "canceled"
        assert "report" not in thread_kinds(identifier)
        assert not [t for t in script.told("lead") if f"reported task {identifier}" in t]


# Reports racing, and a restart


def test_reports_arriving_while_the_giver_is_busy_all_reach_it(
    config: Config, script: Script
) -> None:
    """The lead is mid-run in the same chat when three reports land: none is lost or doubled."""
    lead_gate = threading.Event()

    def lead(request: ModelRequest) -> list[Any]:
        text = request.messages[-1].text
        checked = verify_reports(request)
        if checked is not None:
            return checked
        if is_tool(request):
            return [TextChunk("ok")]
        if text.startswith("Go"):
            return [
                ToolCall(f"a{n}", "team_assign", {**ASSIGN, "objective": f"Part {n}"})
                for n in range(3)
            ]
        if text.startswith("Busy"):
            assert lead_gate.wait(15)
        return [TextChunk("ok")]

    script.handlers = {"lead": lead, "mail": mail_reports}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        # The parts wait until the lead is busy, so their reports land mid-run.
        mail_gate = threading.Event()
        script.gates["mail"] = mail_gate
        chat(client, session, "Go")
        talking = threading.Thread(target=chat, args=(client, session, "Busy thinking"))
        talking.start()
        wait(lambda: any(t.startswith("Busy") for t in script.told("lead")), "the lead busy")
        mail_gate.set()
        wait(lambda: all(t["state"] == "reported" for t in tasks()), "all reported", 30)
        lead_gate.set()
        talking.join(15)
        wait(lambda: all(t["state"] == "verified" for t in tasks()), "all verified", 30)
        woken = "\n".join(script.told("lead"))
        for t in tasks():
            assert woken.count(f"reported task {t['id']}") == 1, woken


def test_a_task_mid_run_when_the_app_restarts_carries_on_and_reports(
    config: Config, script: Script
) -> None:
    settings = quick(config)
    settings = replace(settings, team=replace(settings.team, lease_seconds=1))
    script.handlers = {
        "lead": assigning("Survive"),
        "mail": lambda r: (
            [TextChunk("still")] if is_tool(r) else [ToolCall("l", "list_mail_folders", {})]
        ),
    }
    script.gates["mail"] = threading.Event()
    with app(settings) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Go")
        wait(lambda: script.arrived.get("mail"), "the owner's run")
        identifier = tasks()[0]["id"]
        # The app stops with the run mid-step.
        script.gates["mail"].set()
    script.handlers["mail"] = mail_reports
    del script.gates["mail"]
    with app(settings) as client:
        agent._triggers.wake.set()  # type: ignore[union-attr]
        wait(
            lambda: task(identifier)["state"] in {"verified", "blocked"},
            "settled after restart",
            40,
        )
        state = task(identifier)
        # Either it carried on and was verified, or it's blocked with a reason the giver heard.
        if state["state"] == "blocked":
            assert state["failure"] in team.FAILURES
            wait(lambda: [t for t in script.told("lead") if "blocked" in t], "the giver told", 30)


# Subagents past the pool


def test_six_subagents_asked_four_run_two_are_refused_and_none_is_lost(
    config: Config, script: Script
) -> None:
    def lead(request: ModelRequest) -> list[Any]:
        checked = verify_reports(request)
        if checked is not None:
            return checked
        if is_tool(request):
            return [TextChunk("ok")]
        if request.messages[-1].text.startswith("Split"):
            return [
                ToolCall(f"s{n}", "team_assign", {"to": "@posty", "objective": f"Part {n}"})
                for n in range(6)
            ]
        return [TextChunk("ok")]

    def sub(request: ModelRequest) -> list[Any]:
        if is_tool(request):
            return [TextChunk("Reported.")]
        found = re.search(r"Task (\d+) from your lead", "\n".join(m.text for m in request.messages))
        assert found is not None
        return [report(int(found.group(1)))]

    settings = quick(config, max_running_subagents=4)
    settings = replace(settings, team=replace(settings.team, assignments_per_run=6))
    script.handlers = {"lead": lead, "sub": sub}
    script.gates["sub"] = threading.Event()
    with app(settings) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Split it six ways")
        # The card allows 4 subagents open at once: the rest are refused with the reason.
        wait(lambda: script.arrived.get("sub") == 4, "four at once")
        time.sleep(0.3)
        assert script.arrived["sub"] == 4 and len(tasks()) == 4
        given = next(tool_result(r) for s_, r in script.seen if s_ == "lead" and is_tool(r))
        assert given.count("subagents are already working") == 2
        script.gates["sub"].set()
        wait(lambda: all(t["state"] == "verified" for t in tasks()), "all verified", 40)
        woken = "\n".join(script.told("lead"))
        for t in tasks():
            assert woken.count(f"reported task {t['id']}") == 1


def test_a_failing_subagent_tells_its_giver_and_a_retry_finishes_it(
    config: Config, script: Script
) -> None:
    attempts: list[int] = []

    def sub(request: ModelRequest) -> list[Any]:
        if is_tool(request):
            return [TextChunk("Reported.")]
        attempts.append(1)
        if len(attempts) == 1:
            return [Boom("model fell over")]
        found = re.search(r"Task (\d+) from your lead", "\n".join(m.text for m in request.messages))
        assert found is not None
        return [report(int(found.group(1)))]

    def lead(request: ModelRequest) -> list[Any]:
        checked = verify_reports(request)
        if checked is not None:
            return checked
        if is_tool(request):
            return [TextChunk("ok")]
        if request.messages[-1].text.startswith("Look"):
            return [ToolCall("s", "team_assign", {"to": "@posty", "objective": "Look into X"})]
        return [TextChunk("ok")]

    script.handlers = {"lead": lead, "sub": sub}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Look into X")
        wait(lambda: tasks() and tasks()[0]["state"] == "blocked", "blocked", 30)
        assert tasks()[0]["failure"] == "run_failed"
        wait(lambda: [t for t in script.told("lead") if "blocked" in t], "the giver told", 30)
        spent_before = team.tree_tokens(agent.current().db, tasks()[0]["id"])
        post(client, "team.retry", {"id": tasks()[0]["id"]})
        wait(lambda: tasks()[0]["state"] == "verified", "retried and verified", 30)
        # Both attempts' chats are kept against the task.
        sessions = agent.current().db.fetch_all(
            "SELECT session FROM team_task_sessions WHERE task = ?", (tasks()[0]["id"],)
        )
        assert len(sessions) == 2
        assert team.tree_tokens(agent.current().db, tasks()[0]["id"]) >= spent_before


# Long tasks under pause, and odd moves


def long_lead(objective: str = "Research it") -> Handler:
    def lead(request: ModelRequest) -> list[Any]:
        if is_tool(request):
            return [TextChunk("Started.")]
        if request.messages[-1].text.startswith("Research"):
            return [
                ToolCall(
                    "long",
                    "team_assign",
                    {"to": "@posty", "objective": objective, "long_running": True},
                )
            ]
        return [TextChunk("ok")]

    return lead


LONG = re.compile(r"Task (\d+) from [^\n]*, long-running\.")


def long_runs(parts: int, finish: dict[str, bool]) -> Handler:
    """A long task that starts its parts once, verifies each report, and reports when told."""

    def long(request: ModelRequest) -> list[Any]:
        text = "\n".join(m.text for m in request.messages)
        found = LONG.search(text)
        assert found is not None
        own = int(found.group(1))
        if is_tool(request):
            done = agent.current().db.fetch_all(
                "SELECT COUNT(*) AS n FROM team_tasks WHERE parent = ? AND state != 'verified'",
                (own,),
            )[0]["n"]
            if finish.get("now") and "verified" in tool_result(request) and not done:
                return [report(own, "All parts compared.")]
            return [TextChunk("Waiting.")]
        # Every report this run was told of, wherever in the run it is (a note can come after it).
        waiting = [
            int(n)
            for n in sorted(set(REPORTED.findall(text)), key=int)
            if task(int(n))["state"] == "reported"
        ]
        if waiting:
            return [
                ToolCall(f"v{n}", "team_close", {"task": n, "action": "verify"}) for n in waiting
            ]
        if finish.get("now"):
            return [report(own, "All parts compared.")]
        if "Plan: none yet" in text:
            return [
                ToolCall(f"p{n}", "team_assign", {"to": "@posty", "objective": f"Part {n}"})
                for n in range(parts)
            ]
        return [TextChunk("Carrying on.")]

    return long


class LongScript(Script):
    def who(self, request: ModelRequest) -> str:
        if LONG.search("\n".join(m.text for m in request.messages)) and (
            "Your lead gave you this task" not in request.instructions
        ):
            return "long"
        return super().who(request)


@pytest.fixture
def long_script(monkeypatch: pytest.MonkeyPatch) -> LongScript:
    fake = LongScript()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "script-model"))
    return fake


def sub_reports(request: ModelRequest) -> list[Any]:
    if is_tool(request):
        return [TextChunk("Reported.")]
    found = re.search(r"Task (\d+) from your lead", "\n".join(m.text for m in request.messages))
    assert found is not None
    return [report(int(found.group(1)))]


def test_reports_sent_while_a_long_task_is_paused_arent_lost_when_it_resumes(
    config: Config, long_script: LongScript
) -> None:
    finish: dict[str, bool] = {}
    long_script.handlers = {"lead": long_lead(), "long": long_runs(3, finish), "sub": sub_reports}
    long_script.gates["sub"] = threading.Event()
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Research it")
        wait(lambda: long_script.arrived.get("sub") == 3, "three parts running")
        root = next(t for t in tasks() if t["long_running"])
        post(client, "team.pause", {"id": root["id"]})
        # Each part's step under way is a report: it lands while everything is paused.
        long_script.gates["sub"].set()
        parts = [t for t in tasks() if t["parent"] == root["id"]]
        wait(
            lambda: all(agent.current().active_turn(p["owner_session"]) is None for p in parts),
            "the parts' runs to end",
        )
        time.sleep(0.5)
        assert task(root["id"])["state"] == "paused"
        before = len(long_script.told("long"))
        finish["now"] = True
        post(client, "team.resume", {"id": root["id"]})
        wait(lambda: all(task(p["id"])["state"] == "verified" for p in parts), "parts verified", 40)
        wait(
            lambda: task(root["id"])["state"] in {"reported", "verified"}, "the long task done", 40
        )
        # Every part's report reached the long task, and each was verified once; the person's
        # chat isn't told the long task is blocked while its parts' reports wait.
        assert not [t for t in long_script.told("lead") if "is blocked" in t]
        for p in parts:
            assert "verify" in thread_kinds(p["id"])
        assert len(long_script.told("long")) > before


def test_a_subagent_cant_stop_its_own_task_or_its_giver(config: Config, script: Script) -> None:
    said: list[str] = []

    def sub(request: ModelRequest) -> list[Any]:
        if is_tool(request):
            said.append(tool_result(request))
            return [TextChunk("ok")]
        found = re.search(r"Task (\d+) from your lead", "\n".join(m.text for m in request.messages))
        assert found is not None
        own = int(found.group(1))
        return [
            ToolCall("s1", "stop_work", {"task": own, "why": "bored"}),
            ToolCall("p1", "pause_work", {"task": own}),
        ]

    def lead(request: ModelRequest) -> list[Any]:
        if is_tool(request):
            return [TextChunk("ok")]
        if request.messages[-1].text.startswith("Look"):
            return [ToolCall("s", "team_assign", {"to": "@posty", "objective": "Look into X"})]
        return [TextChunk("ok")]

    script.handlers = {"lead": lead, "sub": sub}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Look into X")
        wait(
            lambda: said or (tasks() and tasks()[0]["state"] not in {"queued", "working"}),
            "settled",
            30,
        )
        time.sleep(0.5)
        identifier = tasks()[0]["id"]
        # It may only say it can't do it; stopping work is the giver's or the person's.
        assert task(identifier)["state"] != "canceled", said
        if said:
            assert "Not done" in said[0] or "No such tool" in said[0] or "not" in said[0].lower()


def test_canceling_a_task_waiting_for_an_answer_ends_it_cleanly(
    config: Config, script: Script
) -> None:
    def mail(request: ModelRequest) -> list[Any]:
        if is_tool(request):
            return [TextChunk("Waiting for the answer.")]
        identifier = contract_task(request)
        if identifier is None:
            return [TextChunk("ok")]
        return [
            ToolCall(
                "q", "team_message", {"task": identifier, "kind": "ask", "text": "Which week?"}
            )
        ]

    script.handlers = {"lead": assigning("Ask me"), "mail": mail}
    with app(quick(config)) as client:
        session = post(client, "session.create")["id"]
        chat(client, session, "Go")
        wait(lambda: tasks() and tasks()[0]["state"] == "input_required", "asked", 30)
        identifier = tasks()[0]["id"]
        mail_calls = len(script.told("mail"))
        post(client, "team.cancel", {"id": identifier})
        time.sleep(1)
        assert task(identifier)["state"] == "canceled"
        # Nobody is woken to answer or carry on a canceled task.
        assert len(script.told("mail")) == mail_calls
        assert task(identifier)["wake"] is None


def test_raising_a_budget_set_to_ask_waits_for_the_person(config: Config, script: Script) -> None:
    """It follows its setting like any other tool (2026-12-07); set to Ask, it waits for a yes."""
    said: list[str] = []

    def lead(request: ModelRequest) -> list[Any]:
        text = request.messages[-1].text
        if is_tool(request):
            said.append(tool_result(request))
            return [TextChunk("Done.")]
        if text.startswith("Research"):
            return [
                ToolCall(
                    "long",
                    "team_assign",
                    {
                        "to": "@posty",
                        "objective": "Research it",
                        "long_running": True,
                        "budget_tokens": 50000,
                    },
                )
            ]
        if text.startswith("Raise"):
            return [
                ToolCall(
                    "raise", "continue_work", {"task": tasks()[0]["id"], "budget_tokens": 300000}
                )
            ]
        return [TextChunk("ok")]

    script.handlers = {"lead": lead}
    with app(quick(config)) as client:
        # The person's usual long-task budget is small, so there's something to raise.
        post(
            client,
            "budgets.save",
            {**client.post("/api/queries/budgets.get").json(), "long_task_tokens": 50000},
        )
        session = post(client, "session.create")["id"]
        chat(client, session, "Research it")
        identifier = wait(lambda: tasks(), "the long task")[0]["id"]
        assert task(identifier)["budget_tokens"] == 50000
        current = post(client, "permissions.get")
        post(client, "permissions.save", {**current, "data": "ask"})
        talking = threading.Thread(target=chat, args=(client, session, "Raise its budget to 300k"))
        talking.start()
        approval = wait(
            lambda: post(client, "approvals.list")["approvals"], "the approval card", 30
        )[0]
        assert "Raise the budget of task" in str(approval) and "300,000" in str(approval)
        # Nothing changes before the person decides.
        assert task(identifier)["budget_tokens"] == 50000
        post(client, "approvals.decide", {"id": approval["id"], "choice": "once"})
        talking.join(30)
        wait(lambda: task(identifier)["budget_tokens"] == 300000, "the raised budget")
