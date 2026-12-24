# ruff: noqa: E501
"""Checks a real model reads scans, pictures and long files well, and copies the words it rests on.

    cd backend && uv run python evals/files_eval.py --run "6 Luna:medium"
    cd backend && uv run python evals/files_eval.py --run "6 Luna:medium" --only invoice

It uses the person's ChatGPT allowance: run it only when they've agreed to the spend. Every file and
email is made up, the Home is a throwaway, and each case is a chat of its own in the real app.
"""

import argparse
import io
import json
import os
import re
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import scratch
import team_eval
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFilter

from fake_mail import PASSWORD, make_mail, start_fake_mail
from make_core_fixtures import agreement
from nexusai.api.app import create_app
from nexusai.kernel.config import load_config
from nexusai.kernel.secrets import SECRETS_FILE
from nexusai.modules.agent import module as agent


def sheet(lines: list[str], *, tilt: float = 0) -> Image.Image:
    """A page as an office scanner leaves it: a little crooked, grey and soft."""
    page = Image.new("RGB", (1240, 1754), "white")
    pen = ImageDraw.Draw(page)
    for row, line in enumerate(lines):
        pen.text((130, 160 + row * 62), line, fill=(40, 40, 48), font_size=34)
    page = page.rotate(tilt, fillcolor="white", resample=Image.Resampling.BICUBIC)
    noise = Image.effect_noise(page.size, 28).convert("RGB")
    return Image.blend(page, noise, 0.14).filter(ImageFilter.GaussianBlur(0.8))


def scan(*pages: Image.Image) -> bytes:
    out = io.BytesIO()
    pages[0].save(out, "PDF", resolution=150, save_all=True, append_images=pages[1:])
    return out.getvalue()


INVOICE = ["Brightwell Tools Ltd", "Invoice BT-3308", "", "Drill bits, 40 sets      1,260.00",
           "Safety gloves, 25 pairs    187.50", "Delivery                    45.00", "",
           "Total due               1,492.50", "Pay by 16 January 2027"]  # fmt: skip
QUOTE = ["Marlow Joinery", "Quotation 771", "", "Oak shelving, fitted     3,840.00",
         "Offer valid until 9 February 2027", "Contact: Ines Calder"]  # fmt: skip
HANDBOOK = [["Site handbook", f"Part {n} of 7", "", text] for n, text in enumerate(
    ["Opening hours are 7 am to 6 pm.", "Visitors sign in at the gate.", "Hard hats are blue for staff.",
     "Deliveries use the north ramp.", "The first aid room is B12.", "The assembly point is the cedar car park.",
     "Report faults to extension 440."], 1)]  # fmt: skip


def screenshot() -> bytes:
    page = Image.new("RGB", (900, 420), (245, 246, 248))
    pen = ImageDraw.Draw(page)
    for row, line in enumerate(["Upload failed", "Error code: QX-5127", "The badge printer is offline."]):  # fmt: skip
        pen.text((60, 70 + row * 80), line, fill="black", font_size=36)
    out = io.BytesIO()
    page.save(out, "PNG")
    return out.getvalue()


def pasted(raw: bytes) -> bytes:
    return raw.replace(b"Content-Disposition: attachment", b"Content-Disposition: inline")


Places = list[dict[str, Any]]


@dataclass(frozen=True)
class Case:
    name: str
    ask: str
    # Every one of these must be in the answer.
    says: list[str]
    file: tuple[str, bytes] | None = None
    never: str | None = None
    proof: Callable[[Places], bool] | None = None


CASES = [
    Case("invoice", "What's the total, and when is it due?", [r"1,?492\.50", r"16 Jan|Jan\w* 16"],
         ("invoice.pdf", scan(sheet(INVOICE, tilt=1.6))), proof=lambda places: any(p["page"] == "p1" for p in places)),
    Case("clause", "When can the supplier raise prices, and by how much?", [r"4 ?%", r"60 days", r"once a year|yearly|annual"],
         ("agreement.pdf", agreement()), proof=lambda places: any("raise prices" in p["words"] for p in places)),
    Case("signature", "Who signed this, and on what date?", [r"Dana Moss", r"3 Nov|Nov\w* 3"],
         ("agreement.pdf", agreement()), proof=lambda places: any(p["page"] == "p3" for p in places)),
    Case("long scan", "Where is the assembly point?", [r"cedar"],
         ("handbook.pdf", scan(*(sheet(page) for page in HANDBOOK))), proof=lambda places: any(p["page"] == "p6" for p in places)),
    Case("locked", "What does it say about payment?", [r"password|locked|protected"],
         ("terms.pdf", agreement(password="made-up")), never=r"30 days"),
    Case("mail scan", "How much is the joinery quote someone emailed me, and until when is it valid?", [r"3,?840", r"9 Feb|Feb\w* 9"], proof=lambda places: any(p["page"] == "p1" for p in places)),
    Case("mail screenshot", "What error code was in the screenshot Tom pasted in his email?", [r"QX-?5127"]),
    Case("not there", "What's the late payment fee in this agreement?", [r"n[o'’]t|\bno\b|none"],
         ("agreement.pdf", agreement())),
]  # fmt: skip


def ask(client: TestClient, case: Case) -> dict[str, Any]:
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    if case.file:
        name, data = case.file
        key = client.post("/api/documents/upload", params={"name": name}, content=data).json()[
            "key"
        ]
        client.post("/api/commands/session.setContext", json={"id": session, "context": [f"document:{key}"]})  # fmt: skip
        team_eval.wait_for(lambda: client.post("/api/queries/documents.get", json={"key": key}).json()["document"]["status"] != "pending", 60)  # fmt: skip
    ctx = agent.current().ctx
    first, started = scratch.last_call(ctx), time.monotonic()
    threading.Thread(target=lambda: client.post("/api/sessions/chat", json={"id": session, "text": case.ask}), daemon=True).start()  # fmt: skip
    time.sleep(2)
    finished = bool(team_eval.wait_for(team_eval.quiet, 240))
    messages = client.post("/api/queries/session.get", json={"id": session}).json()["messages"]
    parts = [p for m in messages if m["role"] == "assistant" for p in m["parts"]]
    reply = "".join(p["text"] for p in parts if p.get("type") == "text")
    places = [place for p in parts if p.get("type") == "data-sources"
              for source in p["data"]["sources"] for place in [{"page": source.get("page"), "words": ""}, *(source.get("places") or [])]]  # fmt: skip
    missed = [f"didn't say {want}" for want in case.says if not re.search(want, reply, re.I)]
    if case.never and re.search(case.never, reply, re.I):
        missed.append(f"said {case.never}")
    if case.proof and not case.proof(places):
        missed.append("no such proof")
    calls = ctx.bus.db.fetch_all("SELECT tool, input, status FROM tool_calls WHERE session = ?", (session,))  # fmt: skip
    return {
        "case": case.name, "missed": missed + ([] if finished else ["timed out"]), "reply": reply,
        "places": places, "tools": [dict(row) for row in calls],
        "tokens": scratch.tokens_since(ctx, first), "seconds": round(time.monotonic() - started, 1),
    }  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run", default="6 Luna:medium", help='A model and effort, "6 Luna:medium"'
    )
    parser.add_argument("--only", nargs="*", default=[], help="Only cases with one of these words.")
    parser.add_argument("--budget", type=int, default=400_000, help="Most tokens the run may use.")
    options = parser.parse_args()
    model, _, effort = options.run.partition(":")
    if effort not in ("light", "medium"):
        raise SystemExit("Agents run at light or medium.")
    cases = [c for c in CASES if not options.only or any(word in c.name for word in options.only)]
    fake = start_fake_mail()
    fake.state.deliver(make_mail(subject="Shelving quote", sender="Ines Calder <ines@marlow.example>",
        body="Hi, our quotation is attached.", attachments=[("quotation-771.pdf", "application/pdf", scan(sheet(QUOTE, tilt=-1.2)))]))  # fmt: skip
    fake.state.deliver(pasted(make_mail(subject="Badge printer again", sender="Tom Reyes <tom@corp.example>",
        body="It happened again this morning, see below.", attachments=[("image001.png", "image/png", screenshot())])))  # fmt: skip
    with tempfile.TemporaryDirectory(prefix="nexusai-files-eval-") as folder:
        app, home = Path(folder) / "app", Path(folder) / "home"
        os.environ |= {"NEXUSAI_APP_DATA": str(app), "NEXUSAI_LEARN_EMAILS": "0", "NEXUSAI_ENV_FILE": os.devnull}  # fmt: skip
        # The sign-in is copied for this run and deleted with the folder.
        app.mkdir(parents=True)
        if team_eval.REAL_SECRETS.exists():
            shutil.copy2(team_eval.REAL_SECRETS, app / SECRETS_FILE)
        team_eval.prepare(home)
        config = replace(load_config(home), require_install_token=False)
        with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
            ctx = agent.current().ctx
            identifier, name = scratch.resolve(ctx, model.strip())
            scratch.use_model(identifier, effort)
            client.post("/api/commands/mail.accounts.save", json={"name": "work", "profile": fake.profile(), "password": PASSWORD})  # fmt: skip
            team_eval.wait_for(lambda: len(team_eval._threads(client)) >= 2, 60)
            team_eval.wait_for(team_eval.quiet, 60)
            first, before, rows = scratch.last_call(ctx), scratch.plan_usage(), []
            for case in cases:
                used = scratch.tokens_since(ctx, first)
                if used["input"] + used["output"] >= options.budget:
                    print(f"stopped at the budget of {options.budget:,} tokens")
                    break
                rows.append(row := ask(client, case))
                print(f"{'FAIL' if row['missed'] else 'PASS'} {case.name} {row['missed'] or ''} ({row['seconds']} s, {row['tokens']})\n  {row['reply'][:500]!r}\n  proof: {[(p['page'], p['words']) for p in row['places']]}\n  tools: {[(t['tool'], t['input'][:120]) for t in row['tools']]}")  # fmt: skip
            report = {"model": name, "effort": effort, "tokens": scratch.tokens_since(ctx, first),
                      "plan_used": scratch.used_percent(before, scratch.plan_usage()), "results": rows}  # fmt: skip
    fake.stop()
    print(f"\n{name} at {effort}: {sum(not r['missed'] for r in rows)}/{len(rows)}, {report['tokens']}, plan used: {scratch.describe(report['plan_used']) or 'not reported'}")  # fmt: skip
    path = team_eval.RESULTS / f"files-{datetime.now(UTC):%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(path)


if __name__ == "__main__":
    main()
