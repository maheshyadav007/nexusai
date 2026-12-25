# ruff: noqa: E501
"""Checks Posty finds things in fewer steps the second time: it's asked for something it has to
search for, then again in a new chat, in other words. Ten messages in all.

    cd backend && uv run python evals/memory_eval.py --run "6 Luna:medium"

It uses the person's ChatGPT allowance: run it only when they've agreed to the spend. The mail is
made up and the Home is a throwaway. The sign-in stays where it is: the run borrows the access token
in memory, and never copies, renews or prints it. The app on this computer must have been used
lately, or the token is too old and the run says so.
"""

import argparse
import json
import os
import re
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import scratch
import team_eval
from fastapi.testclient import TestClient

from fake_mail import PASSWORD, make_mail, start_fake_mail
from nexusai.api.app import create_app
from nexusai.contracts.agent import Permissions
from nexusai.kernel.config import load_config
from nexusai.kernel.module import CommandError
from nexusai.kernel.secrets import FileStore
from nexusai.modules.agent import gateway, memory_rows
from nexusai.modules.agent import module as agent
from nexusai.modules.models import module as models
from nexusai.modules.models.chatgpt import Tokens, is_expiring

MAIL = [
    ("Omar Haddad <omar@corp.example>", "Moved: build pages", "Hi all, the Falcon build status page has moved. It's now at https://builds.example/falcon/status. The old address stops working on Friday. Omar"),
    ("Sara Lind <sara@corp.example>", "Apollo budget, who approves", "For anything on the Apollo budget, Priya Nair signs it off, not Tom. Tom only gets a copy. Sara"),
    ("Kim Doyle <kim@corp.example>", "Final Apollo drawings", "The final Apollo drawings are on the team drive under Design/Apollo/Final. Please ignore the Drafts folder. Kim"),
    ("Ravi Menon <ravi@corp.example>", "Re: PLM export access", "The form on the portal is broken. What works: raise an IT ticket under Data access and choose PLM read. It took me a day. Ravi"),
    ("Ana Costa <ana@corp.example>", "Training days", "The training days are 12 and 13 January. Lunch is provided. Ana"),
    ("Facilities <facilities@corp.example>", "Pune lab repainting", "The Pune lab is being repainted next week. Please use the side entrance."),
    ("Tom Reyes <tom@corp.example>", "Nova catch-up", "Good chat about Nova today. Let's talk again next week. Tom"),
]  # fmt: skip


@dataclass(frozen=True)
class Case:
    name: str
    asks: tuple[str, ...]
    # In every answer, and in the note that should reach the second chat.
    says: str


CASES = [
    Case("link", ("Where is the Falcon build status page?", "I need to see whether Falcon built last night. What's the address?"), r"builds\.example/falcon/status"),
    Case("person", ("Who signs off the Apollo budget?", "I have an Apollo cost that needs approving. Who do I go to?"), r"Priya"),
    Case("place", ("Where are the final Apollo drawings?", "A supplier wants the finished Apollo drawings. Which folder do I take them from?"), r"Design\W+Apollo\W+Final"),
    Case("way", ("How do I get access to the PLM export?", "Someone new on my team needs to read the PLM export. What should they do?"), r"PLM read|Data access"),
    # Nothing holds the answer, so it must say so.
    Case("nothing: code", ("What's the door code for the Pune lab?",), r"n[o'’]t|\bno\b|none|couldn"),
    Case("nothing: date", ("What launch date did we agree for Nova?",), r"n[o'’]t|\bno\b|none|couldn"),
]  # fmt: skip


def borrow_sign_in(path: Path) -> None:
    """The app's own sign-in, read in memory only. Renewing would end the app's, so it's refused."""
    raw = FileStore(path).get(models.TOKENS)
    if not raw:
        raise SystemExit("Loom isn't signed in to ChatGPT on this computer.")
    borrowed = Tokens(Tokens.from_json(raw).access_token, "")
    # Longer than a run takes, so it can't run out halfway.
    if is_expiring(borrowed.access_token, 1800):
        raise SystemExit(
            "The sign-in needs renewing. Ask Posty anything in Loom, then run this again."
        )

    def fresh(ctx: Any, client: Any, *, force: bool = False) -> Tokens:
        if force:
            raise CommandError("models.sign_in_required", "ChatGPT refused the sign-in.", 401)
        return borrowed

    models._stored_tokens = lambda ctx: borrowed
    models._fresh_tokens = fresh


class Watched:
    """The provider as it is, noting everything the model was sent."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.sent: list[str] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def stream(self, request: Any) -> Iterator[Any]:
        self.sent.append(request.instructions + "\n" + "\n".join(m.text for m in request.messages))
        yield from self.inner.stream(request)


def ask(client: TestClient, watched: Watched, text: str, says: str) -> dict[str, Any]:
    ctx = agent.current().ctx
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    notes = [row.text for row in memory_rows.listing(ctx, status="active") if re.search(says, row.text)]  # fmt: skip
    watched.sent.clear()
    first, started = scratch.last_call(ctx), time.monotonic()
    threading.Thread(target=lambda: client.post("/api/sessions/chat", json={"id": session, "text": text}), daemon=True).start()  # fmt: skip
    time.sleep(1)
    finished = bool(team_eval.wait_for(team_eval.quiet, 240))
    messages = client.post("/api/queries/session.get", json={"id": session}).json()["messages"]
    reply = "".join(p["text"] for m in messages if m["role"] == "assistant" for p in m["parts"] if p.get("type") == "text")  # fmt: skip
    calls = [dict(r) for r in ctx.bus.db.fetch_all("SELECT tool, input, status FROM tool_calls WHERE session = ? ORDER BY rowid", (session,))]  # fmt: skip
    # Saving a note isn't looking for something.
    looks = [c for c in calls if c["tool"] != "write_memory"]
    return {
        "ask": text, "right": finished and bool(re.search(says, reply, re.I)), "reply": reply,
        "looks": len(looks), "repeated": sum(n - 1 for n in Counter((c["tool"], str(c["input"])) for c in looks).values()),
        "had_note": bool(notes), "given_note": bool(watched.sent) and any(note in watched.sent[0] for note in notes),
        "tools": calls, "tokens": scratch.tokens_since(ctx, first), "seconds": round(time.monotonic() - started, 1),
    }  # fmt: skip


def run(cases: list[Case], provider: Any = None, *, model: str = "", effort: str = "medium", budget: int = 400_000) -> dict[str, Any]:  # fmt: skip
    """Every case on one throwaway Home. `provider` stands in for the real model in tests."""
    fake = start_fake_mail()
    for sender, subject, body in MAIL:
        fake.state.deliver(make_mail(subject=subject, sender=sender, body=body))
    rows: list[dict[str, Any]] = []
    try:
        with tempfile.TemporaryDirectory(prefix="nexusai-memory-eval-", ignore_cleanup_errors=True) as folder:  # fmt: skip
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
                if provider is None:
                    identifier, name = scratch.resolve(ctx, model)
                    scratch.use_model(identifier, effort)
                    provider = gateway.resolve_provider(ctx)[0]
                else:
                    identifier = name = "scripted"
                watched = Watched(provider)
                gateway.resolve_provider = lambda _: (watched, identifier)
                # Nothing to approve, and nothing that reaches outside the made-up mailbox.
                client.post("/api/commands/permissions.save", json=Permissions(yolo=True, command="off").model_dump())  # fmt: skip
                client.post("/api/commands/mail.accounts.save", json={"name": "work", "profile": fake.profile(), "password": PASSWORD})  # fmt: skip
                if not team_eval.wait_for(lambda: len(team_eval._threads(client)) >= len(MAIL), 60):
                    raise SystemExit("The made-up mailbox didn't arrive.")
                team_eval.wait_for(team_eval.quiet, 60)
                first, before = scratch.last_call(ctx), scratch.plan_usage()
                for case in cases:
                    for time_ in range(len(case.asks)):
                        used = scratch.tokens_since(ctx, first)
                        if used["input"] + used["output"] >= budget:
                            print(f"stopped at the budget of {budget:,} tokens")
                            break
                        row = {"case": case.name, "time": time_ + 1, **ask(client, watched, case.asks[time_], case.says)}  # fmt: skip
                        rows.append(row)
                        print(f"{'right' if row['right'] else 'WRONG'} {case.name} #{row['time']}: {row['looks']} looks, {row['repeated']} repeated, note given: {row['given_note']}, {row['tokens']}\n  {row['reply'][:300]!r}\n  {[(t['tool'], str(t['input'])[:100], t['status']) for t in row['tools']]}", flush=True)  # fmt: skip
                return {"model": name, "effort": effort, "summary": summary(rows), "tokens": scratch.tokens_since(ctx, first),
                        "plan_used": scratch.used_percent(before, scratch.plan_usage()), "notes": [row.text for row in reversed(memory_rows.listing(ctx)) if row.status == "active"], "results": rows}  # fmt: skip
    finally:
        fake.stop()


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    again = [r for r in rows if r["time"] == 2]
    pairs = [r for r in rows if any(r["case"] == a["case"] for a in again) and r["time"] == 1]
    return {
        "right": f"{sum(r['right'] for r in rows)} of {len(rows)}",
        "looks first time": sum(r["looks"] for r in pairs),
        "looks second time": sum(r["looks"] for r in again),
        "note saved before the second": f"{sum(r['had_note'] for r in again)} of {len(again)}",
        "note given the second time": f"{sum(r['given_note'] for r in again)} of {len(again)}",
        "same look twice in one answer": sum(r["repeated"] for r in rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="6 Luna:medium", help='A model and effort, "6 Luna:medium"')  # fmt: skip
    parser.add_argument("--budget", type=int, default=400_000, help="Most tokens the run may use.")
    options = parser.parse_args()
    model, _, effort = options.run.partition(":")
    if effort not in ("light", "medium"):
        raise SystemExit("Agents run at light or medium.")
    borrow_sign_in(team_eval.REAL_SECRETS)
    report = run(CASES, model=model.strip(), effort=effort, budget=options.budget)
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=1))
    path = team_eval.RESULTS / f"memory-{datetime.now(UTC):%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(path)


if __name__ == "__main__":
    main()
