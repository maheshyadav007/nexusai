"""A scripted Posty for tests of tasks, and made-up people who answer. It reads only what a real
model is given: the task as it stands and what came."""

import re
from collections.abc import Callable, Iterator
from typing import Any

from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.modules.agent import module
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall
from test_agent_sessions import new_session, start_turn
from test_agent_work import Script, thread_named, triage_reply, wait
from test_delete_chat import ask, do

RAVI, ANA, KIM = (
    "Ravi Kumar <ravi@example.com>",
    "Ana Silva <ana@example.com>",
    "Kim Lee <kim@example.com>",
)
BUDGET: dict[str, Any] = {
    "title": "Budget numbers from three people",
    "done_when": "All three numbers are in one table with a total",
    "people": [{"name": "Ravi"}, {"name": "Ana"}, {"name": "Kim"}],
    "steps": [
        {"text": "Ravi's number", "person": "Ravi"},
        {"text": "Ana's number", "person": "Ana"},
        {"text": "Kim's number", "person": "Kim"},
    ],
}


def told(request: ModelRequest) -> str:
    return "\n".join([request.instructions, *(m.text for m in request.messages)])


class Run:
    """One model call of a run: the task as it's described, and what this run has done so far."""

    def __init__(self, request: ModelRequest) -> None:
        self.request = request
        self.brief = request.instructions.partition("## The task")[2]
        last = max(i for i, m in enumerate(request.messages) if m.role == "user")
        self.asked = request.messages[last].text
        self.after = request.messages[last + 1 :]
        self.called = [call.name for m in self.after for call in m.tool_calls]
        self.answers = [m.text for m in self.after if m.role == "tool"]

    @property
    def people(self) -> list[tuple[str, str, str]]:
        """Each person: name, where to reach them, how it stands."""
        part = self.brief.partition("People:\n")[2].partition("Steps,")[0]
        return re.findall(r"- (.+?), (\S+@\S+|<EMAIL_\d+>|room \d+ \(.*?\)): (.*)", part)

    @property
    def steps(self) -> list[tuple[str, bool]]:
        found = re.findall(
            r"^\d+\. \[(.)\] (.+?)(?: \(needs .*| \(waits .*|: .*)?$", self.brief, re.M
        )
        return [(text, mark == "x") for mark, text in found]


class Posty(Script):
    """Plays each task by its title. Everything else gets the usual replies."""

    def __init__(self) -> None:
        super().__init__()
        self.plays: dict[str, Callable[[Run], list[Any]]] = {}
        self.runs: list[Run] = []
        self.calls = 0
        # What the chats with the person were given.
        self.chats: list[ModelRequest] = []

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        if "call record_triage" in request.messages[-1].text or (
            request.messages[-1].role == "tool" and "record_triage" in str(request.messages)
        ):
            self.requests.append(request)
            yield from triage_reply()
            return
        if "## The task" not in request.instructions:
            self.chats.append(request)
            yield from super().stream(request)
            return
        run = Run(request)
        self.runs.append(run)
        if self.gate and not self.gate.wait(30):
            raise TimeoutError("The test did not release its model-response gate")
        play = next(play for title, play in self.plays.items() if f'"{title}"' in run.brief)
        for item in play(run):
            if isinstance(item, Exception):
                raise item
            yield item

    def call(self, name: str, **arguments: Any) -> ToolCall:
        self.calls += 1
        return ToolCall(f"t{self.calls}", name, arguments)

    def write(self, name: str, where: str, text: str) -> ToolCall:
        if where.startswith("room"):
            return self.call("messages_reply", room=int(where.split()[1]), text=f"{name}, {text}")
        return self.call("send_mail", to=[where], subject="Your number", body=text)

    def collect(self, run: Run) -> list[Any]:
        """Asks everyone, notes each number that comes, and ends with a table."""
        if not run.called:
            unasked = [p for p in run.people if p[2].startswith("not written")]
            waiting = run.brief.partition("Messages waiting")[2]
            unasked = [p for p in unasked if f"to {p[0]}" not in waiting]
            late = run.asked.partition("due a reminder now:")[2].partition("\n")[0]
            again = [p for p in run.people if p[0] in late]
            wrote = [self.write(n, w, "please send me your number.") for n, w, _ in unasked]
            wrote += [self.write(n, w, "a short reminder about your number.") for n, w, _ in again]
            if wrote:
                return wrote
        if "update_plan" not in run.called:
            found = dict(re.findall(r"NUMBER (\w+) ([\d,]+)", run.asked))
            steps = []
            for text, done in run.steps:
                number = next((n for who, n in found.items() if text.startswith(who)), None)
                steps.append(
                    {"text": text, "state": "done", "note": number}
                    if number and not done
                    else {"text": text, "state": "done" if done else "pending"}
                )
            if found:
                return [self.call("update_plan", steps=steps)]
        if run.answers and "call save_checkpoint" in run.answers[-1]:
            numbers = re.findall(r"^- .*?: ([\d,]+)$", run.answers[-1], re.M)
            return [self.call("save_checkpoint", summary=f"| Total |\n| {total(numbers)} |")]
        return [TextChunk("Waiting for the rest.")]


def total(numbers: list[str]) -> str:
    return f"{sum(int(n.replace(',', '')) for n in numbers):,}"


# What the test does


def db() -> Any:
    return module.current().db


def idle() -> bool:
    busy = "SELECT 1 FROM agent_turns WHERE closed = 0"
    queued = "SELECT 1 FROM trigger_runs WHERE status IN ('pending', 'running')"
    asked = "SELECT 1 FROM wait_checks WHERE done = 0"
    bus = module.current().ctx.bus
    looked_at = bus.db.fetch_all("SELECT MIN(seq) AS seq FROM event_cursors")[0]["seq"]
    # Until every change has been looked at, and nothing it set off still runs.
    return looked_at >= bus.latest_seq() and not db().fetch_all(
        f"{busy} UNION ALL {queued} UNION ALL {asked}"
    )


def task(client: TestClient, identifier: int) -> dict[str, Any]:
    return dict(ask(client, "tasks.get", id=identifier))


def say_all(client: TestClient, posty: Posty, session: str, text: str, *replies: list[Any]) -> str:
    """The person writes; Posty answers as scripted. Returns what its last call was given."""
    posty.replies = list(replies)
    start_turn(client, session, text)
    wait(lambda: not posty.replies and idle(), "the answer")
    return told(posty.chats[-1])


def set_up(
    client: TestClient, posty: Posty, given: dict[str, Any], text: str = "", session: str = ""
) -> dict[str, Any]:
    """A task from a chat, shown and not started."""
    session = session or new_session(client)
    names = " ".join(str(p["name"]) for p in given.get("people", []))
    said = say_all(
        client, posty, session, text or f"Please do this: {given['title']} {names}",
        [posty.call("propose_task", **given)], [TextChunk("Here it is.")],
    )  # fmt: skip
    rows = db().fetch_all("SELECT id FROM tasks WHERE set_up_in = ? ORDER BY id DESC", (session,))
    assert rows, said[-1500:]
    return task(client, rows[0]["id"])


def know(client: TestClient, fake: FakeMail, *people: str) -> None:
    """Mail from each, so their addresses are known."""
    for person in people:
        fake.state.deliver(
            make_mail(subject=f"Hi from {person}", sender=person, body="Hello there.")
        )
    for person in people:
        thread_named(client, f"Hi from {person.split()[0]}")
    wait(idle, "their mail to be read")


def waking(identifier: int) -> int:
    """Its wake-ups that still wait or run."""
    from nexusai.modules.agent import task_runs

    return len(task_runs._live(db(), identifier))


def sent_to(fake: FakeMail) -> list[str]:
    return [address for mail in fake.sent for address in mail["to"]]


def message_id(fake: FakeMail, address: str) -> str:
    raw = next(m["raw"] for m in reversed(fake.sent) if address in m["to"]).decode()
    found = re.search(r"^Message-ID:\s*(<[^>]+>)", raw, re.M | re.I)
    assert found
    return found[1]


def answer(fake: FakeMail, who: str, body: str, **given: Any) -> None:
    fake.state.deliver(make_mail(subject=given.pop("subject", "Re: Your number"), sender=who, body=body, **given))  # fmt: skip


def answered(client: TestClient, identifier: int, count: int) -> None:
    """Until this many answers are noted on the task and it's at rest."""
    wait(
        lambda: db().fetch_all("SELECT COUNT(*) AS n FROM task_answers WHERE task = ?", (identifier,))[0]["n"] >= count,
        "the answer to be noted",
    )  # fmt: skip
    wait(
        lambda: idle() and not db().fetch_all(
            "SELECT 1 FROM task_answers a JOIN tasks t ON t.id = a.task WHERE a.task = ?"
            " AND a.seen IS NULL AND t.done_by = 'posty' AND t.status = 'in_progress'", (identifier,)),
        "it to be read",
    )  # fmt: skip


def start(client: TestClient, identifier: int) -> None:
    do(client, "tasks.start", id=identifier)
    wait(
        lambda: db().fetch_all("SELECT 1 FROM routines WHERE task = ?", (identifier,)) and idle(),
        "its first run",
    )


def send_ready(client: TestClient, identifier: int) -> None:
    ready = [m["id"] for m in task(client, identifier)["messages"] if m["state"] != "sent"]
    do(client, "tasks.send", ids=ready)
    wait(idle, "it to come to rest")


def before_session_lines() -> None:
    """Back to a database from before chats kept what their sessions said."""
    with db().transaction() as tx:
        for row in tx.execute(
            "SELECT name FROM sqlite_master WHERE type = 'trigger' AND name LIKE 'session_line%'"
        ).fetchall():
            tx.execute(f"DROP TRIGGER {row['name']}")
        tx.execute("DROP TABLE session_lines")
        tx.execute("DROP TABLE session_files")
        tx.execute("DELETE FROM migrations WHERE id LIKE 'agent_session_lines_%'")
