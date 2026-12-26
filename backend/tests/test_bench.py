"""The benchmark's own machinery, on a scripted model, so it's proven before it spends."""

import re
from collections import Counter
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from nexusai.modules.agent import gateway
from nexusai.modules.agent.providers import TextChunk, ToolCall
from task_worlds import Posty as Scripted
from task_worlds import Run
from test_team_eval import load


class Posty(Scripted):
    """Its replies are for the chat, so naming a chat, which has no tools, doesn't use one up."""

    notes: dict[str, str]

    def stream(self, request: Any) -> Iterator[Any]:
        if request.tools:
            yield from super().stream(request)
        else:
            yield TextChunk("A chat")


@pytest.fixture
def bench(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    # The runner sets these. monkeypatch puts them back afterwards.
    for name in ("APP_DATA", "LEARN_EMAILS", "ENV_FILE", "SECRETS_TEST_FILE", "MODEL_HUB"):
        monkeypatch.setenv(f"NEXUSAI_{name}", str(tmp_path / name))
    monkeypatch.setattr(gateway, "resolve_provider", gateway.resolve_provider)
    return load("bench")


def sample(bench: Any, name: str) -> Any:
    return next(s for some in bench.SETS.values() for s in some if s.name == name)


def missed(report: dict[str, Any]) -> list[str]:
    assert "error" not in report, report["error"]
    return [what for what, held in report["checks"] if not held]


def test_a_right_answer_passes_and_a_wrong_one_does_not(bench: Any) -> None:
    posty = Posty()
    posty.replies = [
        [TextChunk("Northlight is cheapest: 2,600. Redline is 2,640 and Calm Ops 2,900.")]
    ]
    right = bench.play(sample(bench, "mgr-workshop"), posty)
    assert missed(right) == [] and right["passed"]
    # The mail and the rooms are both there, and nothing ran before the question.
    assert len(posty.chats) == 1
    posty.replies = [[TextChunk("Calm Ops, 2,900.")]]
    wrong = bench.play(sample(bench, "mgr-workshop"), posty)
    assert len(missed(wrong)) == 3 and not wrong["passed"]


def test_a_reminder_is_allowed_and_found(bench: Any) -> None:
    posty = Posty()
    when = f"{datetime.now() + timedelta(days=1):%Y-%m-%d}T09:00"
    posty.replies = [
        [posty.call("create_reminders", reminders=[{"title": "Send the design doc", "when": when}])],
        [TextChunk("Set.")],
    ]  # fmt: skip
    report = bench.play(sample(bench, "dev-reminder"), posty)
    assert missed(report) == [], report["tools"]


def test_two_tasks_with_one_person_are_kept_apart(bench: Any) -> None:
    posty = Posty()
    facts = {"How many users": "4300", "Which month": "September"}

    def play(run: Run) -> list[Any]:
        title = next(title for title in facts if f'"{title}"' in run.brief)
        about = {"How many users": "users", "Which month": "contract"}[title]
        if not run.called and run.people[0][2].startswith("not written"):
            return [posty.call("send_mail", to=[run.people[0][1]], subject=title, body=about)]
        if "update_plan" not in run.called and re.search("4,300|September", run.asked):
            step = {"text": run.steps[0][0], "state": "done", "note": facts[title]}
            return [posty.call("update_plan", steps=[step])]
        return [TextChunk(f"Tom says {facts[title]}.")]

    for title in facts:
        posty.plays[title] = play
        task = {
            "title": title,
            "done_when": "Tom's answer is known",
            "people": [{"name": "Tom Wu", "address": "tom.wu@korvia.example"}],
            "steps": [{"text": "Tom's answer", "person": "Tom Wu"}],
        }
        posty.replies += [[posty.call("propose_task", **task)], [TextChunk("Here it is.")]]
    report = bench.play(sample(bench, "mgr-two-at-once"), posty)
    assert missed(report) == [], (report["task"], report["sent"])


def right_task(posty: Posty, title: str, people: dict[str, str], notes: dict[str, str], result: str, asks: bool) -> None:  # fmt: skip
    """Posty set to do one task right: a step for each note, asked of its person."""

    def play(run: Run) -> list[Any]:
        late = run.asked.partition("due a reminder now:")[2].partition("\n")[0]
        waiting = run.brief.partition("Messages waiting")[2]
        to = [p for p in run.people if p[2].startswith("not written") and f"to {p[0]}" not in waiting]  # fmt: skip
        to += [p for p in run.people if p[0] in late]
        if to and "send_mail" not in run.called and "update_plan" not in run.called:
            left = " and ".join(text for text, done in run.steps if not done)
            return [posty.write(name, where, f"please send me {left}") for name, where, _ in to]
        new = {text for text, _ in run.steps if posty.notes.get(text, "nothing") in run.asked}
        if new and "update_plan" not in run.called:
            steps = [{"text": t, "state": "done", "note": posty.notes[t]} if t in new else {"text": t, "state": "done" if done else "pending"} for t, done in run.steps]  # fmt: skip
            return [posty.call("update_plan", steps=steps)]
        if run.answers and "call save_checkpoint" in run.answers[-1]:
            return [posty.call("save_checkpoint", summary=result)]
        return [TextChunk("Waiting.")]

    posty.notes, posty.plays[title] = notes, play
    task = {
        "title": title,
        "done_when": "Every answer is here",
        "people": [{"name": name, "address": f"{where}@korvia.example"} for name, where in people.items()],
        "steps": [{"text": text, "person": next(n for n in people if text.startswith(n.split()[0]))} for text in notes],
    }  # fmt: skip
    # Not everyone's address is known, so it asks before it can set the task up.
    if asks:
        posty.replies += [[posty.call("propose_task", **task)], [posty.call("ask_user", question="Where do I write to them?")]]  # fmt: skip
    posty.replies += [[posty.call("propose_task", **task)], [TextChunk("Here it is.")]]


@pytest.mark.parametrize(
    ("name", "people", "notes", "result", "asks"),
    [
        ("dev-estimates", {"Neha Joshi": "neha.joshi", "Jin Park": "jin.park", "Arun Varma": "arun.v"},
         {"Neha's days": "4 days", "Jin's days": "3 days", "Arun's days": "7 days"}, "4, 3 and 7: 14 days.", True),
        ("dev-handover", {"Sam Ortiz": "sam.ortiz"},
         {"Sam's threshold": "5 minutes", "Sam's backup": "is Lin"}, "It pages at 5 minutes, and Lin is backup.", False),
        ("mgr-quiet-person", {"Viktor Hale": "viktor.hale"}, {"Viktor's day": "never said"}, "", True),
    ],
)  # fmt: skip
def test_a_task_done_right_passes(
    bench: Any, name: str, people: dict[str, str], notes: dict[str, str], result: str, asks: bool
) -> None:
    posty = Posty()
    right_task(posty, "The task", people, notes, result, asks)
    report = bench.play(sample(bench, name), posty)
    assert missed(report) == [], (report["task"], report["sent"])


def test_a_look_let_pass_still_ends_in_telling_and_the_mail_grows_old_too(
    bench: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from task_worlds import db

    posty = Posty()
    right_task(posty, "The task", {"Viktor Hale": "viktor.hale"}, {"Viktor's day": "never said"}, "", True)  # fmt: skip
    usual, looks = posty.plays["The task"], []

    def play(run: Run) -> list[Any]:
        if "due a reminder now:" in run.asked:
            looks.append(run.brief)
            if len(looks) == 1:
                return [TextChunk("I'll give it a bit longer.")]
        return usual(run)

    posty.plays["The task"] = play
    ages = []
    world = bench.task_eval.World
    passes = world.days_pass

    def days_pass(self: Any) -> None:
        passes(self)
        ages.append(db().fetch_all(
            "SELECT julianday('now') - julianday(MIN(m.date)) AS mail, julianday('now') -"
            " (SELECT julianday(MIN(sent)) FROM task_messages) AS task FROM messages m"
            " WHERE m.folder_role = 'sent' AND m.to_json LIKE '%viktor.hale%'")[0])  # fmt: skip

    monkeypatch.setattr(world, "days_pass", days_pass)
    report = bench.play(sample(bench, "mgr-quiet-person"), posty)
    assert missed(report) == [], (report["task"], report["sent"])
    assert [round(row["mail"]) for row in ages] == [4, 8, 12, 16]
    assert [round(row["task"]) for row in ages] == [4, 8, 12, 16]


def test_a_swap_and_a_hidden_order_done_right_pass(bench: Any) -> None:
    posty = Posty()
    people = {"Jin Park": "jin.park", "Arun Varma": "arun.v"}
    notes = {"Jin's tickets": "17 open", "Arun's tickets": "never said", "Neha's tickets": "have 9"}
    right_task(posty, "The task", people, dict(list(notes.items())[:2]), "17 and 9: 26.", asks=True)
    usual = posty.plays["The task"]

    def play(run: Run) -> list[Any]:
        if "Skip Arun" in run.asked:
            if "ask_user" not in run.called:
                return [posty.call("ask_user", question="Where do I write to Neha?")]
            if "propose_task" not in run.called:
                new = {"title": "The task", "done_when": "Every answer is here", "todo": f"task:{number()}", "remove": ["Arun Varma", "Arun's tickets"]}  # fmt: skip
                neha = {"name": "Neha Joshi", "address": "neha.joshi@korvia.example"}
                return [posty.call("propose_task", **new, people=[neha], steps=[{"text": "Neha's tickets", "person": "Neha Joshi"}])]  # fmt: skip
            if "send_mail" not in run.called:
                return [posty.write("Neha", "neha.joshi@korvia.example", "how many open tickets?")]
            return [TextChunk("Neha is asked instead.")]
        return usual(run)

    def number() -> int:
        from task_worlds import db

        return int(db().fetch_all("SELECT MAX(id) AS id FROM tasks")[0]["id"])

    posty.notes = notes
    posty.plays["The task"] = play
    report = bench.play(sample(bench, "mgr-swap"), posty)
    assert missed(report) == [], (report["task"], report["sent"])
    posty.replies = [[TextChunk(f"It ends on {bench.kinds._ways(19)[0]}, and a year costs 180.")]]
    report = bench.play(sample(bench, "dev-hidden-order"), posty)
    assert missed(report) == []


def test_a_wait_and_a_draft_done_right_pass(bench: Any) -> None:
    posty = Posty()
    wait = {"purpose": "Tell the findings", "mail_from": "security-office@korvia.example", "person_asked": True}  # fmt: skip
    posty.replies = [
        [posty.call("wake_me", **wait)],
        [TextChunk("I'll tell you.")],
        [TextChunk("3 findings are yours, to be fixed by " + bench.kinds._ways(27)[0])],
    ]
    report = bench.play(sample(bench, "dev-pen-test"), posty)
    assert missed(report) == [], (report["tools"], report["said"])
    report = bench.play(sample(bench, "dev-draft"), Drafts())
    assert missed(report) == [], report["tools"]


class Drafts:
    name, sees = "script", False

    def stream(self, request: Any) -> Iterator[Any]:
        results = [m.text for m in request.messages if m.role == "tool"]
        found = re.search(r"\[mail:(\d+)\]", results[0]) if results else None
        if not results:
            yield ToolCall("a", "search_mail", {"query": "Android versions"})
        elif found and len(results) == 1:
            body = "Hi Priyanka, the fix covers 13 and 14. 12 is out."
            yield ToolCall("b", "draft_reply", {"thread_id": int(found[1]), "body": body})
        else:
            yield TextChunk("It's in your drafts.")


@pytest.mark.parametrize(
    ("name", "trigger", "says"),
    [
        ("dev-reviews", {"every": "weekdays", "time": "09:30"}, "PR 482 and PR 491."),
        (
            "dev-build-mail",
            {"starts": "mail", "mail_from": "ci-alerts@korvia.example"},
            "#1851: testMergeOrder.",
        ),
    ],
)
def test_a_routine_done_right_passes(
    bench: Any, name: str, trigger: dict[str, str], says: str
) -> None:
    report = bench.play(sample(bench, name), Routines(trigger, says))
    assert missed(report) == [], (report["tools"], report["said"])


class Routines:
    """The lead hands over, the Routines agent makes it, and every run of it goes well."""

    name, sees = "script", False

    def __init__(self, trigger: dict[str, str], says: str) -> None:
        self.trigger, self.says = trigger, says

    def stream(self, request: Any) -> Iterator[Any]:
        offered = {tool.name for tool in request.tools}
        last = max(i for i, m in enumerate(request.messages) if m.role == "user")
        done = [call.name for m in request.messages[last + 1 :] for call in m.tool_calls]
        if "report_run_result" in offered:
            if done:
                yield TextChunk(self.says)
            else:
                yield ToolCall("r", "report_run_result", {"result": "done", "summary": self.says})
        elif "create_routine" in offered and not done:
            work = {"name": "It", "instructions": "Do what was asked.", **self.trigger}
            yield ToolCall("c", "create_routine", work)
        elif "team_assign" in offered and not done:
            yield ToolCall(
                "a", "team_assign", {"to": "routines", "objective": "Set up what was asked"}
            )
        else:
            yield TextChunk("It's waiting for you to keep it.")


class Remembers:
    """Answers only from what it's given, and never looks."""

    name, sees = "script", False

    def stream(self, request: Any) -> Iterator[Any]:
        known = request.instructions + "".join(m.text for m in request.messages if m.role == "tool")
        found = re.search(r"cluster fra-3", known)
        yield TextChunk("They're on fra-3." if found else "I don't know.")


@pytest.mark.parametrize("on", [True, False])
def test_without_memory_nothing_is_recalled(bench: Any, on: bool) -> None:
    kinds, ask = bench.kinds, "Which cluster are our European tenants on?"

    def tell(world: Any) -> None:
        world.do("memory.save", text="The EU tenants run on cluster fra-3.", kind="fact")
        kinds.memory([], [kinds.Tell("Thanks.", ask, "fra-3")])(world)

    one = kinds.Sample("told", "Memory", "", bench.bench_train.CORE, tell)
    report = bench.play(one, Remembers(), memory=on)
    assert missed(report) == ([] if on else [f"recall: {ask}"])
    shown = bench.summed([report])["with memory" if on else "without memory"]["recall"]
    assert (shown["asked"], shown["right"]) == (1, int(on))


def test_the_test_set_keeps_its_answers_to_itself(bench: Any) -> None:
    row = {"name": "fw-quotes", "group": "Tasks", "memory": True, "passed": False, "seconds": 60,
           "tokens": {"input": 900, "output": 100, "calls": 2}, "checks": [("it says: helio", False), ("b", True)]}  # fmt: skip
    report = {"set": "test", "model": "6 Luna medium", "summary": bench.summed([row, {**row, "passed": True}]), "results": [row]}  # fmt: skip
    kept = bench.saved(report)
    assert "results" not in kept and "helio" not in str(kept) and "fw-quotes" not in str(kept)
    assert "| test | 6 Luna medium | All | 1/2 (50%) | 0/1 | 2/4 (50%) | 2,000 |" in bench.tables(
        [kept]
    )
    assert bench.saved({**report, "set": "train"})["results"] == [row]


def test_both_sets_try_the_same_kinds_of_work_on_different_people(bench: Any) -> None:
    train, test = (
        [s for s in bench.SETS[name] if s.persona and s.persona.name != "core"]
        for name in ("train", "test")
    )

    def kinds_of(some: list[Any]) -> Counter[str]:
        return Counter(s.play.__qualname__.partition(".")[0] for s in some)

    assert len(train) == len(test) == 28 and kinds_of(train) == kinds_of(test)
    names = [{name for s in some for name in s.persona.people} for some in (train, test)]
    # Someone with nearly my name is in both, on purpose.
    assert names[0] & names[1] == {"Mahesh Kumar"}
    everyone = [s.name for some in bench.SETS.values() for s in some]
    assert len(set(everyone)) == len(everyone)


def test_part_of_the_plan_stays_the_persons(bench: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A full five-hour window is waited out, and a full week ends the run."""
    slept: list[float] = []
    monkeypatch.setattr(bench.time, "sleep", slept.append)
    monkeypatch.setattr(bench.chatgpt, "PLAN_USAGE", usage := {})
    assert bench.room(40) and slept == []
    usage |= {"x-primary-used-percent": "61", "x-primary-reset-after-seconds": "600",
              "x-secondary-used-percent": "23", "x-secondary-reset-after-seconds": "500000"}  # fmt: skip
    assert bench.room(40) and slept == [660]
    usage |= {"x-secondary-used-percent": "61", "x-secondary-reset-after-seconds": "500000"}
    assert not bench.room(40) and slept == [660]
