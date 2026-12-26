# ruff: noqa: F811
"""A chat belongs to the agent given the task (decided 2026-12-26): what the person writes there
goes to that agent, whoever gave the task is told, and results go all the way up, complete and
once, with several agents at work and one of them leading its own team."""

import json
import re
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import cards, gateway, installs, team
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall
from test_team import ASSIGN, SPEAKER, TeamScript, chat, lead, mail, post, task_row, wait

FILES = {
    ".claude-plugin/plugin.json": json.dumps({"name": "buying", "version": "1.0.0"}),
    "agents/vendor-lead.md": (
        "---\nname: vendor-lead\ndescription: Compares vendors with its team.\n"
        "nexusai:\n  mayAssignTo: [pricing, security]\n---\nYou lead a vendor review.\n"
    ),
    "agents/pricing.md": "---\nname: pricing\ndescription: Checks prices.\n---\nYou check prices.\n",
    "agents/security.md": "---\nname: security\ndescription: Checks security.\n---\nYou check security.\n",
    "agents/drafter.md": "---\nname: drafter\ndescription: Drafts letters.\n---\nYou draft letters.\n",
    "agents/reviewer.md": "---\nname: reviewer\ndescription: Reviews contracts.\n---\nYou review contracts.\n",
}
RESULTS = {
    "Pricing": "Acme is 12% cheaper over three years.",
    "Security": "Both passed. Globex lacks a SOC 2 report.",
    "Drafter": "The letter is ready.",
    "Reviewer": "Clause 4 has no date.",
    "Vendor lead": "Choose Acme.\n\nIt is 12% cheaper and passed security.\n\nGlobex lacks SOC 2.",
}
IDS = {
    "Vendor lead": "buying:vendor-lead",
    "Pricing": "buying:pricing",
    "Security": "buying:security",
    "Drafter": "buying:drafter",
    "Reviewer": "buying:reviewer",
}
REPORTED = re.compile(r"reported task (\d+)")


def give(call: str, to: str, objective: str) -> ToolCall:
    return ToolCall(call, "team_assign", {"to": to, "objective": objective})


class Company(TeamScript):
    """Every agent does its job: Posty hands out, the vendor lead hands on, the rest answer."""

    def __init__(self) -> None:
        super().__init__()
        self.hand_out: list[ToolCall] = []

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        match = SPEAKER.search(request.instructions)
        speaker = match.group(1) if match else "?"
        with self.lock:
            self.requests.append((speaker, request))
            queue = self.queues.get(speaker) or []
            reply = queue.pop(0) if queue else None
        yield from reply if reply is not None else self.work(speaker, request)

    def work(self, speaker: str, request: ModelRequest) -> list[Any]:
        said = "\n".join(m.text for m in request.messages)
        if speaker == "Vendor lead":
            if "Acme is 12%" in said and "Globex lacks a SOC" in said:
                return [TextChunk(RESULTS[speaker])]
            if "given to" not in said:
                return [
                    TextChunk("I'll split this."),
                    give("p", "@buying-pricing", "Compare prices"),
                    give("s", "@buying-security", "Check security"),
                ]
            return [TextChunk("Waiting for the rest.")]
        if speaker in RESULTS:
            return [TextChunk(RESULTS[speaker])]
        found = REPORTED.search(request.messages[-1].text) if request.messages else None
        if found and request.messages[-1].role == "user":
            return [
                ToolCall(
                    f"v{found.group(1)}",
                    "team_close",
                    {"task": int(found.group(1)), "action": "verify"},
                )
            ]
        return [TextChunk("ok")]


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Company:
    fake = Company()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "script-model"))
    return fake


def started(config: Config, wait_seconds: float = 0) -> TestClient:
    quick = replace(
        config,
        agent=replace(config.agent, triage_retry_seconds=0.1),
        team=replace(config.team, assign_wait_seconds=wait_seconds),
    )
    return TestClient(create_app(quick), base_url="http://127.0.0.1:4100")


def hire() -> None:
    installs.propose_files(agent.current().ctx, FILES, "a folder", "person")
    wait(lambda: cards.card(agent.current().db, "buying:reviewer"), "the agents")


def tasks() -> dict[str, Any]:
    rows = agent.current().db.fetch_all("SELECT * FROM team_tasks ORDER BY id")
    return {row["owner"]: row for row in rows}


def reports(task: int) -> list[str]:
    rows = agent.current().db.fetch_all(
        "SELECT text FROM agent_channel WHERE task = ? AND kind = 'report' ORDER BY id", (task,)
    )
    return [row["text"] for row in rows]


def news(task: int, session: str) -> int:
    """How often a chat was woken for a task."""
    return len(
        agent.current().db.fetch_all(
            "SELECT 1 FROM agent_turns WHERE cause = ? AND session = ? AND origin = 'task-report'",
            (f"task:{task}", session),
        )
    )


def quiet() -> bool:
    db = agent.current().db
    return not db.fetch_all("SELECT 1 FROM agent_turns WHERE closed = 0") and not db.fetch_all(
        "SELECT 1 FROM team_tasks WHERE wake IS NOT NULL"
    )


def settled(count: int) -> bool:
    found = tasks()
    return len(found) == count and all(r["state"] == "verified" for r in found.values()) and quiet()


GIVEN = [
    give("1", "@buying-vendor-lead", "Pick a vendor"),
    give("2", "@buying-drafter", "Draft the letter"),
    give("3", "@buying-reviewer", "Review the contract"),
]


@pytest.mark.parametrize("many", [1, 2, 3])
def test_every_final_message_goes_up_complete_and_once(
    config: Config, script: Company, many: int
) -> None:
    """2, 3 and 4 agents and up at once, one leading its own two."""
    with started(config) as client:
        hire()
        session = post(client, "session.create")["id"]
        script.say(lead(), GIVEN[:many], [TextChunk("They're on it.")])
        chat(client, session, "Get the vendor chosen")
        wait(lambda: settled(many + 2), "everything to finish", 40)
        found = tasks()
        for name, words in RESULTS.items():
            if IDS[name] not in found:
                continue
            row = found[IDS[name]]
            assert reports(row["id"]) == [words], name
            assert news(row["id"], row["assigner_session"]) == 1, name
        # The lead's parts are its own: they came back to its chat, never to Posty's.
        top = found["buying:vendor-lead"]
        for part in ("buying:pricing", "buying:security"):
            assert found[part]["assigner_session"] == top["owner_session"]
        told = "\n".join(script.told(lead()))
        assert RESULTS["Vendor lead"] in told
        # What's new for the person is the chat they asked in, not each agent's own.
        unread = client.post("/api/queries/sessions.unread", json={}).json()["items"]
        assert [item["session"] for item in unread] == [session]


def test_final_messages_come_back_inside_a_waiting_turn(config: Config, script: Company) -> None:
    """As in the app, where giving a task waits a while for a quick result."""
    with started(config, 20) as client:
        hire()
        session = post(client, "session.create")["id"]
        script.say(lead(), GIVEN[:1], [TextChunk("Choose Acme.")])
        chat(client, session, "Get the vendor chosen")
        wait(quiet, "everything to finish", 40)
        top = tasks()["buying:vendor-lead"]
        assert reports(top["id"]) == [RESULTS["Vendor lead"]]
        assert news(top["id"], session) == 0
        assert RESULTS["Vendor lead"] in script.told(lead())[1]


def test_writing_to_an_agent_that_finished_puts_it_back_to_work(
    config: Config, script: Company
) -> None:
    with started(config) as client:
        hire()
        session = post(client, "session.create")["id"]
        script.say(lead(), [GIVEN[1]], [TextChunk("On it.")])
        chat(client, session, "Write the letter")
        wait(lambda: settled(1), "the letter")
        row = tasks()["buying:drafter"]
        script.say("Drafter", [TextChunk("Now it is in French.")])
        chat(client, row["owner_session"], "Make it French")
        wait(lambda: settled(1) and len(reports(row["id"])) == 2, "the new result")
        asked = [r for s, r in script.requests if s == "Drafter"][-1]
        assert "Make it French" in asked.messages[-1].text
        assert not any("New note" in m.text for m in asked.messages), "told twice"
        after = task_row(row["id"])
        assert after["owner_session"] == row["owner_session"], "the same chat"
        assert after["outcome"] == "Now it is in French."
        assert news(row["id"], session) == 2
        # Posty hears what was asked, not only the answer.
        assert "note from the person: Make it French" in script.told(lead())[-2]


def test_a_new_result_far_below_goes_all_the_way_up(config: Config, script: Company) -> None:
    with started(config) as client:
        hire()
        session = post(client, "session.create")["id"]
        script.say(lead(), GIVEN[:1], [TextChunk("On it.")])
        chat(client, session, "Get the vendor chosen")
        wait(lambda: settled(3), "the first result", 40)
        found = tasks()
        top, pricing = found["buying:vendor-lead"], found["buying:pricing"]
        script.say("Pricing", [TextChunk("Over five years Globex is cheaper.")])
        script.say("Vendor lead", [TextChunk("Choose Globex for five years.")])
        chat(client, pricing["owner_session"], "Use five years")
        wait(lambda: settled(3) and len(reports(top["id"])) == 2, "the new result", 40)
        assert reports(pricing["id"])[-1] == "Over five years Globex is cheaper."
        assert reports(top["id"])[-1] == "Choose Globex for five years."
        assert news(pricing["id"], top["owner_session"]) == 2 and news(top["id"], session) == 2


def test_a_question_can_be_answered_in_the_agents_own_chat(config: Config, script: Company) -> None:
    with started(config) as client:
        session = post(client, "session.create")["id"]
        ask = {"task": 1, "kind": "ask", "text": "PLM or Projects?"}
        script.say(lead(), [ToolCall("a", "team_assign", ASSIGN)], [TextChunk("On it.")])
        script.say(mail(), [ToolCall("q", "team_message", ask)])
        chat(client, session, "File it")
        wait(lambda: tasks() and task_row(1)["state"] == "input_required" and quiet(), "ask")
        report = {"task": 1, "action": "report", "outcome": "Filed under PLM."}
        script.say(mail(), [ToolCall("r", "team_close", report)])
        chat(client, task_row(1)["owner_session"], "PLM")
        wait(lambda: settled(1), "the result")
        assert reports(1) == ["Filed under PLM."]
        kinds = [m["kind"] for m in post(client, "team.task", {"id": 1})["messages"]]
        assert kinds == ["assign", "ask", "answer", "report", "verify"]
        # It still works on its task: it may move mail, and may ask the person who's there.
        last = [r for s, r in script.requests if s == mail()][-1]
        assert "The person wrote this to you in the chat of a task" in str(last)


def test_words_typed_while_it_works_wait_and_then_go_to_it(config: Config, script: Company) -> None:
    with started(config) as client:
        hire()
        session = post(client, "session.create")["id"]
        script.say(lead(), [GIVEN[1]], [TextChunk("On it.")])
        chat(client, session, "Write the letter")
        wait(lambda: settled(1), "the letter")
        own = tasks()["buying:drafter"]["owner_session"]
        post(client, "session.queue.add", {"session": own, "text": "Shorter"})
        wait(lambda: settled(1) and len(reports(1)) == 2, "the new result")
        assert "Shorter" in "\n".join(script.told("Drafter"))


@pytest.mark.parametrize("queued", [False, True])
def test_things_put_beside_a_message_go_to_that_agent(
    config: Config, script: Company, queued: bool
) -> None:
    with started(config) as client:
        hire()
        session = post(client, "session.create")["id"]
        script.say(lead(), [GIVEN[1]], [TextChunk("On it.")])
        chat(client, session, "Write the letter")
        wait(lambda: settled(1), "the letter")
        own = tasks()["buying:drafter"]["owner_session"]
        for words in ("Prices in rupees", "Taken out again"):
            assert post(client, "session.attach", {"id": own, "refs": [f"text:{words}"]})["items"]
        post(client, "session.setContext", {"id": own, "context": ["text:Prices in rupees"]})
        if queued:
            post(client, "session.queue.add", {"session": own, "text": "Use this"})
        else:
            chat(client, own, "Use this")
        wait(lambda: settled(1) and len(reports(1)) == 2, "the new result")
        asked = [r for s, r in script.requests if s == "Drafter"][-1].messages[-1].text
        assert "Use this" in asked and "Prices in rupees" in asked
        assert "Taken out again" not in asked
        view = client.post("/api/queries/session.context", json={"id": own}).json()
        assert view["items"] == [], "the box is empty for the next one"
        # An agent's own chat, with no task in it, takes none.
        refused = client.post(
            "/api/commands/session.attach", json={"id": "mail-agent", "refs": ["text:x"]}
        )
        assert refused.json()["code"] == "session.managed"


def test_the_giver_is_told_what_the_person_said(config: Config, script: Company) -> None:
    with started(config) as client:
        session = post(client, "session.create")["id"]
        script.say(lead(), [ToolCall("a", "team_assign", ASSIGN)], [TextChunk("On it.")])
        chat(client, session, "File it")
        wait(lambda: tasks() and quiet(), "the task")
        post(client, "team.note", {"id": 1, "text": "Skip newsletters"})
        assert "to Mail agent: Skip newsletters" in team.live_block(agent.current().db, "session")
