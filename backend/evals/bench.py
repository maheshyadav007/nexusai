# ruff: noqa: E501
"""Loom's benchmark: a developer's and a manager's real work, with made-up mail and rooms.

    cd backend && uv run python evals/bench.py --list
    cd backend && uv run python evals/bench.py --runs "6 Luna:medium"                     # train
    cd backend && uv run python evals/bench.py --runs "6 Luna:medium" --only dev-quotes --repeat 3
    cd backend && uv run python evals/bench.py --runs "6 Luna:medium,6.1 Terra:medium" --set test
    cd backend && uv run python evals/bench.py --compare evals/results/bench-train-*.json

Two sets of the same kinds of work. Prompts and code are changed by the train set only. The test set
shows whether that helped in general, so its scores are shown and saved without its answers.
Memory samples run twice, with Posty's memory and without it, to show what memory is worth.

It uses the person's ChatGPT allowance: run it only when they've agreed to the spend. Mail goes only
to a fake server on this computer, and each sample gets its own throwaway Home. The sign-in is
borrowed as in memory_eval.py: from the app's own folder, or with NEXUSAI_APP_DATA=<folder>/.test-instance
from the test copy's.
"""

import argparse
import json
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import bench_kinds as kinds
import bench_test
import bench_train
import memory_eval
import scratch
import task_eval
import team_eval

from nexusai.modules.models import chatgpt

SETS = {"train": bench_train.TRAIN.samples, "test": bench_test.TEST.samples}


def play(sample: kinds.Sample, provider: Any = None, *, memory: bool = True, **given: Any) -> dict[str, Any]:  # fmt: skip
    """One sample on its own Home. What breaks counts as failed, so it can't stop the rest."""
    started = time.monotonic()
    if sample.persona:
        given |= {"mail": kinds.mailbox(sample.persona), "prepare": kinds.set_up(sample.persona)}
    try:
        with scratch.memory(memory):
            report = task_eval.run(sample.play, provider, **given)
    except (Exception, SystemExit) as error:  # noqa: BLE001
        report = {"checks": [("it ran", False)], "error": repr(error)}
        print(report["error"], flush=True)
    used = report.get("tokens") or {"calls": 0, "input": 0, "output": 0, "cached": 0}
    return {
        **report, "name": sample.name, "group": sample.group, "memory": memory, "tokens": used,
        "passed": bool(report["checks"]) and all(held for _, held in report["checks"]),
        "seconds": round(time.monotonic() - started, 1),
    }  # fmt: skip


def room(leave: int) -> bool:
    """Whether the plan has room for another sample, with `leave` percent kept for the person. A full
    five-hour window is waited out. A full week isn't."""
    while scratch.plan_used() > 100 - leave:
        usage = scratch.plan_usage()
        full = [k for k, v in usage.items() if k.endswith("used-percent") and v > 100 - leave]
        wait = max(usage.get(k.replace("used-percent", "reset-after-seconds"), 1e9) for k in full)
        if wait > 6 * 3600:
            return False
        print(f"the plan is {scratch.plan_used():.0f}% used: waiting {wait / 60:.0f} minutes", flush=True)  # fmt: skip
        time.sleep(wait + 60)
        chatgpt.PLAN_USAGE.clear()
    return True


def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What a set of runs comes to. `steady` counts samples that passed every time."""
    checks = [held for row in rows for _, held in row["checks"]]
    names = {row["name"] for row in rows}
    failed = {row["name"] for row in rows if not row["passed"]}
    return {
        "samples": len(names), "steady": len(names - failed),
        "runs": len(rows), "passed": sum(row["passed"] for row in rows),
        "checks": len(checks), "held": sum(checks), "broke": sum("error" in row for row in rows),
        "tokens": sum(row["tokens"]["input"] + row["tokens"]["output"] for row in rows),
        "cached": sum(row["tokens"].get("cached", 0) for row in rows),
        "calls": sum(row["tokens"]["calls"] for row in rows),
        "minutes": round(sum(row["seconds"] for row in rows) / 60, 1),
    }  # fmt: skip


def remembered(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Asked again after finding it, and asked for what they were told: right, looks and tokens."""
    asked = [one for row in rows for one in row.get("extra", {}).get("memory", [])]
    out: dict[str, Any] = {}
    for kind in ("first", "again", "recall"):
        some = [one for one in asked if one["kind"] == kind]
        out[kind] = {"asked": len(some), "right": sum(one["right"] for one in some), "looks": sum(one["looks"] for one in some), "tokens": sum(one["tokens"] for one in some)}  # fmt: skip
    return out


def summed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Memory-off runs are only for the memory comparison, so they don't lower the score."""
    on = [row for row in rows if row["memory"]]
    groups = {group: score([r for r in on if r["group"] == group]) for group in dict.fromkeys(r["group"] for r in on)}  # fmt: skip
    return {
        "all": score(on), "groups": groups,
        "with memory": remembered(on), "without memory": remembered([r for r in rows if not r["memory"]]),
    }  # fmt: skip


def share(part: int, whole: int) -> str:
    return f"{part}/{whole}" + (f" ({round(100 * part / whole)}%)" if whole else "")


def tables(reports: list[dict[str, Any]]) -> str:
    """Every run side by side, then what memory did in each."""
    out = ["| Set | Model | Work | Passed | Passed every time | Checks held | Tokens | Of them cached | Calls | Minutes |", "|---" * 10 + "|"]  # fmt: skip
    for report in reports:
        head = f"| {report['set']} | {report['model']} "
        for name, s in [("All", report["summary"]["all"]), *report["summary"]["groups"].items()]:
            out.append(f"{head}| {name} | {share(s['passed'], s['runs'])} | {s['steady']}/{s['samples']} | {share(s['held'], s['checks'])} | {s['tokens']:,} | {s.get('cached', 0):,} | {s['calls']} | {s['minutes']} |")  # fmt: skip
    if broke := sum(report["summary"]["all"]["broke"] for report in reports):
        out += ["", f"{broke} runs broke before the end and count as failed. That's the app or the benchmark, not the model."]  # fmt: skip
    out += ["", "| Set | Model | Memory | Asked again: right | Looks | Tokens | Told earlier: right | Tokens |", "|---" * 8 + "|"]  # fmt: skip
    for report in reports:
        for arm in ("with memory", "without memory"):
            again, told = report["summary"][arm]["again"], report["summary"][arm]["recall"]
            if again["asked"] or told["asked"]:
                out.append(f"| {report['set']} | {report['model']} | {arm} | {share(again['right'], again['asked'])} | {again['looks']} | {again['tokens']:,} | {share(told['right'], told['asked'])} | {told['tokens']:,} |")  # fmt: skip
    return "\n".join(out)


def saved(report: dict[str, Any]) -> dict[str, Any]:
    """The test set's answers and misses aren't kept, so nothing gets changed by them."""
    if report["set"] == "test":
        return {key: value for key, value in report.items() if key != "results"}
    return report


def plan(samples: list[kinds.Sample], memory: str, repeat: int) -> list[tuple[kinds.Sample, bool]]:
    arms = {"both": (True, False), "on": (True,), "off": (False,)}[memory]
    # Any other sample starts with nothing to remember, so it runs with memory only.
    return [(s, on) for _ in range(repeat) for s in samples for on in (arms if s.group == "Memory" else (True,))]  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", default="6 Luna:medium", help='Models and efforts, "6 Luna:medium,6.1 Terra:medium"')  # fmt: skip
    parser.add_argument("--set", default="train", choices=SETS)
    parser.add_argument("--only", default="", help="Train samples from --list, with commas.")
    parser.add_argument("--memory", default="both", choices=("both", "on", "off"))
    parser.add_argument("--repeat", type=int, default=1, help="How often each sample runs.")
    parser.add_argument("--budget", type=int, default=8_000_000, help="No sample starts once a model has used this many tokens.")  # fmt: skip
    parser.add_argument("--leave", type=int, default=40, help="Percent of the ChatGPT plan's limits kept for the person.")  # fmt: skip
    parser.add_argument("--compare", type=Path, nargs="+", help="Only shows earlier results side by side.")  # fmt: skip
    parser.add_argument("--list", action="store_true")
    options = parser.parse_args()
    if options.list:
        for name, samples in SETS.items():
            print(f"\n{name}: {len(samples)} samples, {dict(Counter(s.group for s in samples))}")
            for s in samples:
                print(f"  {s.name:20} {s.group:9} {s.what}")
        return
    if options.compare:
        print(tables([json.loads(path.read_text()) for path in options.compare]))
        return
    test = options.set == "test"
    if test and options.only:
        raise SystemExit("The test set always runs whole: a part of it would point at what to fix.")
    names = options.only.split(",") if options.only else [s.name for s in SETS[options.set]]
    if unknown := set(names) - {s.name for s in SETS[options.set]}:
        raise SystemExit(f"No sample is called {', '.join(sorted(unknown))}. See --list.")
    todo = plan([s for s in SETS[options.set] if s.name in names], options.memory, options.repeat)
    runs = [run.strip().partition(":") for run in options.runs.split(",")]
    if any(effort not in ("light", "medium") for _, _, effort in runs):
        raise SystemExit("Agents run at light or medium.")
    scratch.no_real_mail()
    if test:
        task_eval.World.quiet = True
    reports = []
    for model, _, effort in runs:
        rows: list[dict[str, Any]] = []
        report = {"set": options.set, "model": f"{model} {effort}", "whole": True, "at": f"{datetime.now(UTC):%Y-%m-%d %H:%M}"}  # fmt: skip
        path = team_eval.RESULTS / f"bench-{options.set}-{datetime.now(UTC):%Y%m%d-%H%M%S}.json"
        for number, (sample, memory) in enumerate(todo, 1):
            if sum(r["tokens"]["input"] + r["tokens"]["output"] for r in rows) >= options.budget:
                print(f"stopped at the budget of {options.budget:,} tokens: {len(todo) - number + 1} runs left out")  # fmt: skip
                report["whole"] = False
                break
            if not room(options.leave):
                print(f"stopped: the week's limit has only {options.leave}% left, {len(todo) - number + 1} runs left out")  # fmt: skip
                report["whole"] = False
                break
            # Read again each time: the app may have renewed it since.
            memory_eval.borrow_sign_in(team_eval.REAL_SECRETS)
            print(f"\n== {report['model']}, {number} of {len(todo)}" + ("" if test else f": {sample.name}{'' if memory else ', without memory'}"), flush=True)  # fmt: skip
            row = play(sample, memory=memory, model=model, effort=effort)
            if scratch.plan_used() >= 100 and room(options.leave):
                # The plan ran out during it, which says nothing about the model.
                memory_eval.borrow_sign_in(team_eval.REAL_SECRETS)
                row = play(sample, memory=memory, model=model, effort=effort)
            rows.append(row)
            report |= {"summary": summed(rows), "results": rows}
            path.write_text(json.dumps(saved(report), indent=1, ensure_ascii=False, default=str))
        reports.append(report)
        print(path)
    print("\n" + tables([r for r in reports if "summary" in r]))


if __name__ == "__main__":
    main()
