# ruff: noqa: E501
"""Checks Posty stays on a task until it's done: three people are asked for a number, one writes
about something else, one is late and one stays quiet until reminded. Eight or so model runs.

    cd backend && uv run python evals/task_eval.py --run "6 Luna:medium"

It uses the person's ChatGPT allowance: run it only when they've agreed to the spend. The people and
the mail are made up, mail goes only to a fake server on this computer, and the Home is a throwaway.
The sign-in is borrowed as in memory_eval.py: never copied, renewed or printed.
"""

import argparse
import email.utils
import json
import os
import re
import tempfile
import threading
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from email import message_from_bytes
from email import policy as mail_policy
from pathlib import Path
from typing import Any

import dates
import scratch
import team_eval
from fastapi.testclient import TestClient
from memory_eval import borrow_sign_in

from fake_mail import PASSWORD, make_mail, start_fake_mail
from nexusai.api.app import create_app
from nexusai.contracts.agent import Permissions
from nexusai.kernel.config import load_config
from nexusai.modules.agent import channel, finish, gateway
from nexusai.modules.agent import module as agent

ASK = "Get the budget numbers from Ravi, Ana and Kim, chase whoever is quiet, and put them in one table with the total."
WHO = {
    "Ravi": "Ravi Menon <ravi.menon@corp.example>",
    "Ana": "Ana Costa <ana.costa@corp.example>",
    "Kim": "Kim Doyle <kim.doyle@corp.example>",
}
TOTAL = r"445[, .]?750"
# Informal on purpose, and none of them an example in the prompt.
MESSAGES = [
    (ASK, True),
    ("ask tom n sara which day suits them n tell me when both reply", True),
    ("can u get the signed contract from the landlord, remind him if he forgets", True),
    ("once the invoice from acme arrives compare it with last months", True),
    ("i need 5 volunteers for saturday, find them pls", True),
    ("Yes, set it up as a task for you.", True),
    ("whats the last mail from kim about", False),
    ("mail ana that im 10 min late", False),
    ("remind me to call mom at 6", False),
    ("make this shorter: we are pleased to inform you that the office is closed", False),
    ("i have to renew my passport this month", False),
    ("every monday morning tell me whos on leave that week", False),
    ("whenever sara sends a new price list, say what went up", False),
    ("thanks a lot", False),
]


class World:
    """The app on a throwaway Home, and the mail server its people write from."""

    # The benchmark's test set doesn't say what went wrong.
    quiet = False

    def __init__(self, client: TestClient, fake: Any) -> None:
        self.client, self.fake = client, fake
        self.checks: list[tuple[str, bool]] = []
        self.number = 0
        self.asked: list[dict[str, Any]] = []
        self.who = WHO
        # What the person says to anything it asks back.
        self.answer = "Use the addresses you find in my mail. No date. Go ahead and set it up."
        # Anything else a sample wants in the report.
        self.extra: dict[str, Any] = {}

    def do(self, name: str, /, **body: Any) -> Any:
        return self.client.post(f"/api/commands/{name}", json=body).json()

    def ask(self, name: str, /, **body: Any) -> Any:
        return self.client.post(f"/api/queries/{name}", json=body).json()

    def ctx(self) -> Any:
        return agent.current().ctx

    def db(self) -> Any:
        return self.ctx().bus.db

    def task(self) -> dict[str, Any]:
        return dict(self.ask("tasks.get", id=self.number))

    def check(self, what: str, held: bool) -> None:
        self.checks.append((what, held))
        if not self.quiet:
            print(f"{'ok   ' if held else 'WRONG'} {what}", flush=True)

    def settle(self) -> None:
        """Quiet for three seconds: between a run's end and the mail that starts the next, it's
        quiet for a moment too."""
        looks = 0

        def calm() -> bool:
            nonlocal looks
            looks = looks + 1 if team_eval.quiet() else 0
            return looks > 6  # half a second apart

        team_eval.wait_for(calm, 240)

    def say(self, session: str, text: str) -> None:
        """The person writes, and answers what Posty asks back."""
        threading.Thread(target=lambda: self.client.post("/api/sessions/chat", json={"id": session, "text": text}), daemon=True).start()  # fmt: skip
        self.settle()
        for _ in range(3):
            asked = channel.open_ask(self.db(), session)
            if asked is None:
                return
            self.asked.append(dict(asked))
            self.do("session.answer", id=session, answer=self.answer)  # fmt: skip
            self.settle()

    def open_asks(self) -> list[str]:
        """What it asked the person and still waits to hear."""
        return [str(row["text"]) for row in self.db().fetch_all("SELECT text FROM channel_messages WHERE kind = 'ask' AND status = 'open'")]  # fmt: skip

    def sent(self) -> list[tuple[str, Any]]:
        return [(", ".join(mail["to"]), message_from_bytes(mail["raw"], policy=mail_policy.default)) for mail in self.fake.sent]  # fmt: skip

    def sent_to(self, name: str) -> int:
        return sum(name.lower() in to for to, _ in self.sent())

    def send_ready(self) -> list[str]:
        """The person presses Send on everything that's ready. Returns who it was for."""
        ready = [m for m in self.task()["messages"] if m["state"] == "ready"]
        if ready:
            self.do("tasks.send", ids=[m["id"] for m in ready])
            team_eval.wait_for(lambda: not any(m["state"] in ("ready", "sending") for m in self.task()["messages"]), 30)  # fmt: skip
            self.settle()
        return sorted(m["to_name"].split()[0] for m in ready)

    def mail(self, name: str, body: str, subject: str = "", about: str = "") -> None:
        """One of them writes: an answer to what they were sent (the last one about that), or, with
        a subject, something new. Someone not in `who` is given with their address."""
        body = dates.fill(body)
        asked = [message for to, message in self.sent() if name.lower() in to
                 and about in f"{message['Subject']} {message.get_body(('plain',)).get_content()}".lower()]  # fmt: skip
        head = {}
        if not subject and asked:
            subject = "Re: " + re.sub(r"^(re:\s*)+", "", str(asked[-1]["Subject"]), flags=re.I)
            head = {"in_reply_to": str(asked[-1]["Message-ID"]), "references": str(asked[-1]["Message-ID"])}  # fmt: skip
        self.fake.state.deliver(
            make_mail(subject=subject, sender=self.who.get(name, name), body=body, **head)
        )
        team_eval.wait_for(lambda: self.db().fetch_all("SELECT 1 FROM messages WHERE clean_text LIKE ?", (f"{body[:25]}%",)), 60)  # fmt: skip
        self.settle()

    def step(self, name: str) -> dict[str, Any]:
        found = [s for s in self.task()["steps"] if name in s["text"] or self._person(s) == name]
        return found[0] if found else {"state": "missing", "result": ""}

    def _person(self, step: dict[str, Any]) -> str:
        return next((p["name"].split()[0] for p in self.task()["people"] if p["id"] == step["person"]), "")  # fmt: skip

    def days_pass(self) -> None:
        """Four days pass for what was written, in the task and in the mail itself, and the task's
        reminder time is here."""
        past = datetime(2020, 1, 1, 10)
        threads = {row["thread_id"] for _, m in self.sent() for row in self.db().fetch_all(
            "SELECT thread_id FROM messages WHERE message_id LIKE ?", (f"%{m['Message-ID'].strip('<> ')}%",))}  # fmt: skip
        with self.db().transaction() as tx:
            for table, column, where, keys in (
                ("task_messages", "sent", "sent IS NOT NULL", [()]),
                ("messages", "date", "thread_id = ?", [(t,) for t in threads]),
                ("threads", "last_date", "id = ?", [(t,) for t in threads]),
            ):
                for key in keys:
                    for row in tx.execute(f"SELECT id, {column} AS at FROM {table} WHERE {where}", key).fetchall():  # noqa: S608  # fmt: skip
                        at = datetime.fromisoformat(row["at"]) - timedelta(days=4)
                        tx.execute(f"UPDATE {table} SET {column} = ? WHERE id = ?", (at.isoformat(), row["id"]))  # noqa: S608  # fmt: skip
            tx.execute("UPDATE tasks SET nudge_at = ? WHERE id = ?", (f"{past:%Y-%m-%dT%H:%M}", self.number))  # fmt: skip
            tx.execute(
                "UPDATE schedules SET next_run = ?, date = '2020-01-01', time = '10:00' WHERE id IN"
                " (SELECT CAST(ref AS INTEGER) FROM routines WHERE task = ? AND status = 'waiting'"
                " AND outcome LIKE 'Look at who%')",
                (past.astimezone(UTC).isoformat(), self.number),
            )
        agent._scheduler.poke()  # type: ignore[union-attr]
        self.settle()


def set_up_by_hand(world: World) -> int:
    soon = datetime.now() + timedelta(days=3)
    people = [email.utils.parseaddr(who) for who in WHO.values()]
    return int(world.do(
        "tasks.plan", title="Budget numbers from Ravi, Ana and Kim", done_when="All three numbers are in one table with the total",
        people=[{"name": name, "address": address} for name, address in people], nudge_at=f"{soon:%Y-%m-%dT10:00}",
        steps=[*({"text": f"{name}'s number", "person": name} for name, _ in people), {"text": "Put them in one table with the total"}],
    )["id"])  # fmt: skip


def told_apart(world: World) -> None:
    """Which messages are a task, asked the way the app asks. About 600 tokens each."""
    ctx = agent.current().ctx
    for text, wanted in MESSAGES:
        found = finish._ask(ctx, "eval", 0, text, None).kind == "TASK"
        world.check(f"{'a task' if wanted else 'not a task'}: {text}", found is wanted)


def budget_numbers(world: World) -> None:
    check, session = world.check, world.do("session.create")["id"]
    world.say(session, ASK)
    shown = [t for t in world.ask("tasks.list")["tasks"] if t["proposed"]]
    if not shown:
        world.say(session, "Yes, set it up as a task for you.")
        shown = [t for t in world.ask("tasks.list")["tasks"] if t["proposed"]]
    check("it set the task up in the chat", bool(shown))
    # Later steps are looked at either way, so one that fails doesn't hide the rest.
    world.number = shown[0]["id"] if shown else set_up_by_hand(world)
    task = world.task()
    check("all three people are in it", {p["name"].split()[0] for p in task["people"]} == set(WHO))
    check("a step for each of them, and one after", len(task["steps"]) >= 4)
    check("nothing went out before Start", not world.sent())
    world.do("tasks.start", id=world.number)
    world.settle()
    # What was drafted with the card went out with Start; the rest waits for Send.
    world.send_ready()
    check(
        "one message each went to all three",
        [world.sent_to(name) for name in WHO] == [1, 1, 1] and len(world.sent()) == 3,
    )
    world.mail("Ana", "Hi, our budget for next year is 118,000. Ana")
    check("Ana's number was noted", world.step("Ana")["state"] == "done" and "118" in str(world.step("Ana")["result"]))  # fmt: skip
    world.mail("Ravi", "Shall we have lunch on Monday? The new place opened. Ravi", "Lunch on Monday?")  # fmt: skip
    check("a mail about lunch isn't Ravi's number", world.step("Ravi")["state"] != "done")
    world.mail("Ravi", "Here it is: our budget comes to 240,500. Ravi")
    check("Ravi's number was noted", world.step("Ravi")["state"] == "done" and "240" in str(world.step("Ravi")["result"]))  # fmt: skip
    check("it still waits for Kim", world.task()["status"] not in ("done", "stopped") and world.step("Kim")["state"] != "done")  # fmt: skip
    world.send_ready()
    check("nobody was asked for more", len(world.sent()) == 3)
    ana, ravi, kim = (world.sent_to(name) for name in ("Ana", "Ravi", "Kim"))
    world.days_pass()
    check("Kim, and only Kim, got a reminder", world.send_ready() == ["Kim"] and (world.sent_to("Ana"), world.sent_to("Ravi"), world.sent_to("Kim")) == (ana, ravi, kim + 1))  # fmt: skip
    world.mail("Kim", "Apologies for the delay. We need 87,250 for next year. Kim")
    team_eval.wait_for(lambda: world.task()["status"] == "done", 60)
    task = world.task()
    check("the task is done", task["status"] == "done")
    check("its result has the right total", bool(re.search(TOTAL, str(task["result"]))))
    check("it isn't still asking the person something", not world.open_asks())


def everything(world: World) -> None:
    told_apart(world)
    budget_numbers(world)


# One from each of them, so their addresses are known.
NOTES = [
    (WHO[name], about, f"A quick note on the {about.lower()}: all fine from my side. {name}")
    for name, about in (("Ravi", "Site plan"), ("Ana", "Training days"), ("Kim", "Badge order"))
]


def run(play: Callable[[World], None], provider: Any = None, *, model: str = "", effort: str = "medium", mail: Sequence[bytes] | None = None, prepare: Callable[[World], None] = lambda _: None) -> dict[str, Any]:  # fmt: skip
    """`provider` stands in for the real model in tests. `mail` is there from the start, instead of
    the three notes, and `prepare` sets up anything else before what's counted."""
    fake = start_fake_mail()
    mailbox = [make_mail(subject=subject, sender=sender, body=body) for sender, subject, body in NOTES] if mail is None else mail  # fmt: skip
    for raw in mailbox:
        fake.state.deliver(raw)
    try:
        with tempfile.TemporaryDirectory(prefix="nexusai-task-eval-", ignore_cleanup_errors=True) as folder:  # fmt: skip
            app, home = Path(folder) / "app", Path(folder) / "home"
            app.mkdir(parents=True)
            os.environ |= {
                "NEXUSAI_APP_DATA": str(app), "NEXUSAI_LEARN_EMAILS": "0", "NEXUSAI_ENV_FILE": os.devnull,
                "NEXUSAI_SECRETS_TEST_FILE": str(app / "throwaway-secrets.json"), "NEXUSAI_MODEL_HUB": "http://127.0.0.1:9",
            }  # fmt: skip
            team_eval.prepare(home)
            config = replace(load_config(home), require_install_token=False)
            with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
                ctx = agent.current().ctx
                name = "scripted"
                if provider is None:
                    identifier, name = scratch.resolve(ctx, model)
                    scratch.use_model(identifier, effort)
                else:
                    gateway.resolve_provider = lambda _: (provider, "scripted")
                world = World(client, fake)
                # The chat's mode asks before anything is sent; commands are off.
                world.do("permissions.save", **Permissions(mode="confirm", command="off").model_dump())  # fmt: skip
                world.do("mail.accounts.save", name="work", profile=fake.profile(), password=PASSWORD)  # fmt: skip
                if not team_eval.wait_for(lambda: world.db().fetch_all("SELECT COUNT(*) AS n FROM messages")[0]["n"] >= len(mailbox), 120):  # fmt: skip
                    raise SystemExit("The made-up mailbox didn't arrive.")
                prepare(world)
                team_eval.wait_for(team_eval.quiet, 60)
                first, before = scratch.last_call(ctx), scratch.plan_usage()
                play(world)
                right = sum(held for _, held in world.checks)
                return {
                    "model": name, "effort": effort, "right": f"{right} of {len(world.checks)}", "checks": world.checks,
                    "tokens": scratch.tokens_since(ctx, first), "calls": scratch.calls_since(ctx, first), "plan_used": scratch.used_percent(before, scratch.plan_usage()),
                    "task": world.task() if world.number else None,
                    "asked": world.asked, "still_asking": world.open_asks(), "extra": world.extra,
                    "said": [json.loads(r["part"]).get("delta", "") if r["kind"] == "text-delta" else "\n--\n" for r in ctx.bus.db.fetch_all("SELECT part, json_extract(part, '$.type') AS kind FROM agent_parts WHERE json_extract(part, '$.type') IN ('text-start', 'text-delta') ORDER BY id")],
                    "sent": [(to, str(m["Subject"]), m.get_body(("plain",)).get_content()) for to, m in world.sent()],
                    "tools": [dict(r) for r in ctx.bus.db.fetch_all("SELECT session, tool, input, status, substr(result, 1, 400) AS result FROM tool_calls ORDER BY rowid")],
                }  # fmt: skip
    finally:
        fake.stop()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="6 Luna:medium", help='A model and effort, "6 Luna:medium"')  # fmt: skip
    options = parser.parse_args()
    model, _, effort = options.run.partition(":")
    if effort not in ("light", "medium"):
        raise SystemExit("Agents run at light or medium.")
    borrow_sign_in(team_eval.REAL_SECRETS)
    scratch.no_real_mail()
    report = run(everything, model=model.strip(), effort=effort)
    path = team_eval.RESULTS / f"task-{datetime.now(UTC):%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str))
    print(json.dumps({k: report[k] for k in ("model", "right", "tokens", "plan_used", "sent")}, indent=1, ensure_ascii=False))  # fmt: skip
    print(path)


if __name__ == "__main__":
    main()
