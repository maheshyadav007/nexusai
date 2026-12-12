# ruff: noqa: E501 - the sample notes read better on one line each.
"""Intelligence layer step 3: do the extra pushes help the Mail agent judge? (§16)

    cd backend && uv run python evals/push_measure.py --run "5.6 Luna:medium"
    cd backend && uv run python evals/push_measure.py --run "5.6 Luna:medium" --without top-contacts
    cd backend && uv run python evals/push_measure.py --run "5.6 Luna:medium" --without know-how

"full" has the --base parts and the --without parts; "core" has the --base parts only.

About 20 cases with a wanted judgement (what the person corrected it to), each judged twice with
today's context and twice with the core only. The pushes measured (§10, "Pushed into email
judgements today"):
- corrections for all senders (the core keeps only this sender's) and the top-contacts list;
- the labels "addressed to you alone" and "names you" (starred and "marks this important" have no
  data in these cases, so they aren't measured here);
- two samples of how the person writes, when a reply is possible.

It spends the person's ChatGPT allowance: 4 calls a case. Run it only when they've agreed.
"""

import argparse
import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import dates  # noqa: E402
import mail_eval  # noqa: E402
import mail_matrix  # noqa: E402
import scratch  # noqa: E402

from nexusai.modules.agent import gateway, mail_agent, prompts_builder, skills, tools  # noqa: E402
from nexusai.modules.agent.gateway import Layer  # noqa: E402
from nexusai.modules.agent.prompt_data import untrusted  # noqa: E402
from nexusai.modules.agent.providers import Message  # noqa: E402

HERE = Path(__file__).parent
CORP, B5G = HERE / "mail_cases_corp.json", HERE / "mail_cases_b5g.json"
RESULTS = HERE / "results"
NO_REPLY = re.compile(r"no-?reply|notifications?|automated|jira|plm|build|sim-farm|digest", re.I)
# Short notes in each persona's voice, as the sent-mail samples would show them.
SAMPLES = {
    "corp": [
        "Hi Meera, checked the RRC logs: the reestablishment fails after T311 expiry. Will send the fix by tomorrow. Thanks, Arjun",
        "Karthik, the build is fine on our side now. Please go ahead with the release. Arjun",
    ],
    "b5g": [
        "Vikram, the RAN1 contribution draft is in the shared folder. Please review by Thursday. Ananya",
        "Rohit, thanks. Let's take it up in Monday's sync. Ananya",
    ],
}


def own_address(persona: dict[str, str]) -> str:
    found = re.search(r"Their mail addresses: (\S+)", persona["about"])
    return found.group(1).lower() if found else ""


def first_name(persona: dict[str, str]) -> str:
    found = re.search(r"Name: (\w+)", persona["about"])
    return found.group(1) if found else ""


def sender(case: dict[str, Any]) -> str:
    found = re.search(r"<([^>]+)>", case["from"])
    return (found.group(1) if found else case["from"]).lower()


def own_corrections(persona: dict[str, str], who: str) -> str:
    """The core keeps this sender's corrections only."""
    header, *lines = persona["corrections"].splitlines()
    mine = [line for line in lines if who in line]
    return "\n".join([header, *mine]) if mine else ""


# The pushes step 3 measured, by their names in an agent file's `context:` (decision 25).
MEASURED = (
    "corrections",
    "top-contacts",
    "addressed-alone",
    "names-you",
    "writing-samples",
    "know-how",
)
# What step 3 measured, the default for --without.
STEP_3 = MEASURED[:5]


def labels(case: dict[str, Any], persona: dict[str, str], on: set[str]) -> list[str]:
    me, name = own_address(persona), first_name(persona)
    to = {a.strip().lower() for a in case["to"].split(",")}
    out = []
    if "addressed-alone" in on and to == {me} and not case.get("cc"):
        out.append("- The latest incoming message is addressed to the person alone")
    if "names-you" in on and name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", case["body"]):
        out.append(f"- The latest incoming message names the person (“{name}”) in its text")
    return out


def task(case: dict[str, Any], data: dict[str, Any], on: set[str]) -> str:
    text = mail_matrix.task_for(case, data["categories"])
    extra = labels(case, data["persona"], on)
    if extra:
        text += "\n\nMailbox observations, scoped to this conversation:\n" + "\n".join(extra)
    if "writing-samples" in on and not NO_REPLY.search(case["from"]):
        joined = "\n---\n".join(SAMPLES[data["set"]])
        text += "\n\nHow the person writes, from their sent mail:\n" + untrusted(joined)
    return text


def layers(ctx: Any, data: dict[str, Any], case: dict[str, Any], on: set[str]) -> list[Layer]:
    persona = data["persona"]
    built = prompts_builder.build_layers(
        ctx.config,
        "mail",
        instructions=persona["personal"],
        about=persona["about"],
        corrections=persona["corrections"]
        if "corrections" in on
        else own_corrections(persona, sender(case)),
        mailbox=persona["mailbox"] if "top-contacts" in on else "",
        know=prompts_builder.know_how() if "know-how" in on else "",
        db=ctx.bus.db,
        skills=skills.index(ctx, "mail"),
        tools=tools.TRIAGE_TOOLS,
        scratch="your scratch folder",
    )
    now = datetime.now().astimezone().strftime("%A %d %B %Y %H:%M")
    return [*built, Layer("This run", f"New mail arrived.\nNow: {now}")]


def load_cases(extra: int) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    corp = dates.fill_all(json.loads(CORP.read_text("utf-8")))
    b5g = dates.fill_all(json.loads(B5G.read_text("utf-8")))
    corp["set"], b5g["set"] = "corp", "b5g"
    picked = [(c, corp) for c in corp["cases"] if "want" in c]
    # From the second persona, the cases its corrections or top contacts are about come first.
    pushed = b5g["persona"]["corrections"] + b5g["persona"]["mailbox"]
    judged = [c for c in b5g["cases"] if "want" in c]
    judged.sort(key=lambda c: sender(c) not in pushed)
    return picked + [(c, b5g) for c in judged[:extra]]


def judge(ctx: Any, case: dict[str, Any], data: dict[str, Any], on: set[str]) -> dict[str, Any]:
    told = mail_agent._template("mail-model")
    try:
        done = gateway.call_model(
            ctx,
            agent="mail",
            session=None,
            layers=layers(ctx, data, case, on),
            messages=[Message("user", f"{task(case, data, on)}\n\n{told}")],
            tools=[mail_eval._tool()],
        )
        got = done.tool_calls[0].arguments if done.tool_calls else {"no_call": done.text}
    except Exception as error:  # noqa: BLE001 - recorded, so one failure doesn't end the run
        got = {"error": f"{type(error).__name__}: {error}"}
    missed = mail_eval._missed(case["want"], got) if "error" not in got else [got["error"]]
    return {
        "passed": not missed,
        "missed": missed,
        "importance": got.get("importance"),
        "status": got.get("status"),
        "next_action": got.get("next_action"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, help='Model:effort, e.g. "5.6 Luna:medium"')
    parser.add_argument("--extra", type=int, default=4, help="Cases from the second persona.")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument(
        "--stop-percent",
        type=float,
        default=25.0,
        help="Stop if the 5-hour window used passes this share.",
    )
    parser.add_argument(
        "--without",
        default=",".join(STEP_3),
        help="Parts left out in the second variant, by name, so one can be measured alone.",
    )
    parser.add_argument("--base", default="", help="Parts on in both variants, by name.")
    options = parser.parse_args()
    without = {part.strip() for part in options.without.split(",") if part.strip()}
    base = {part.strip() for part in options.base.split(",") if part.strip()}
    if not (without | base) <= set(MEASURED):
        raise SystemExit(f"--without and --base take some of: {', '.join(MEASURED)}")
    variants = {"full": base | without, "core": base}
    model, _, effort = options.run.partition(":")
    effort = effort.strip().lower() or "medium"
    if effort not in scratch.EFFORTS or effort == "high":
        raise SystemExit("Agents run at light or medium. High is only for the judge.")
    cases = load_cases(options.extra)
    rows: list[dict[str, Any]] = []
    stopped = None
    with scratch.scratch_home() as (ctx, _home):
        identifier, name = scratch.resolve(ctx, model.strip())
        scratch.use_model(identifier, effort)
        first = scratch.last_call(ctx)
        before = scratch.plan_usage()
        started = time.monotonic()
        print(f"{name} at {effort}: {len(cases)} cases, {options.repeats} runs each way")
        for case, data in cases:
            row: dict[str, Any] = {"case": case["id"], "set": data["set"]}
            for variant in ("full", "core"):
                row[variant] = [
                    judge(ctx, case, data, variants[variant]) for _ in range(options.repeats)
                ]
            if not before:
                before = scratch.plan_usage()
            full = sum(r["passed"] for r in row["full"])
            core = sum(r["passed"] for r in row["core"])
            print(f"  full {full}/{options.repeats}  core {core}/{options.repeats}  {case['id']}")
            rows.append(row)
            used = scratch.used_percent(before, scratch.plan_usage())
            window = max((v for k, v in used.items() if "primary" in k), default=0.0)
            if window > options.stop_percent:
                stopped = f"Stopped after {len(rows)} cases: {window}% of the 5-hour window used."
                print(stopped)
                break
        tokens = scratch.tokens_since(ctx, first)
        after = scratch.plan_usage()
    total = len(rows) * options.repeats
    full = sum(r["passed"] for row in rows for r in row["full"])
    core = sum(r["passed"] for row in rows for r in row["core"])
    differ = [
        row
        for row in rows
        if sum(r["passed"] for r in row["full"]) != sum(r["passed"] for r in row["core"])
    ]
    report = {
        "model": name,
        "model_id": identifier,
        "effort": effort,
        "without": sorted(without),
        "base": sorted(base),
        "stopped": stopped,
        "full": f"{full}/{total}",
        "core": f"{core}/{total}",
        "tokens": tokens,
        "seconds": round(time.monotonic() - started, 1),
        "plan_used": scratch.used_percent(before, after),
        "cases": rows,
    }
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{datetime.now(UTC):%Y-%m-%d-%H%M}-push-measure.json"
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(f"\nToday's context: {full}/{total} as wanted. Core only: {core}/{total}.")
    print(f"Tokens: {tokens}. Plan used: {scratch.describe(report['plan_used']) or 'not reported'}")
    for row in differ:
        print(
            f"  differs: {row['case']}  full {[r['missed'] for r in row['full']]}"
            f"  core {[r['missed'] for r in row['core']]}"
        )
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
