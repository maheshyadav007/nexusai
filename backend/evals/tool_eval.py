"""Checks the lead picks the right tool for plain requests, as a run would (To do 19).

    cd backend && uv run python evals/tool_eval.py --runs "6 Luna:light,6.1 Terra:medium"
    cd backend && uv run python evals/tool_eval.py --runs "6 Luna:light" --repeat 3

It uses the person's ChatGPT allowance, roughly 10,000 tokens a case. Run it only when the person
has agreed to the spend. It runs on a throwaway Home: no mail, tasks or memory of theirs is read.

Each case gives the lead its real prompt and the tools a run starts with. When it calls find_tools,
it's answered as a run would answer it, and the tools found are added; up to two look-ups. The
first other tool it picks is graded against the case's list. Run it before and after renaming tools.
"""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import scratch
from langchain_core.utils.function_calling import convert_to_openai_tool

from nexusai.api.app import MODULES
from nexusai.modules.agent import app_commands, gateway, knowledge, tools
from nexusai.modules.agent.gateway import Layer
from nexusai.modules.agent.providers import Message, ToolCall, ToolSpec

CASES = Path(__file__).with_name("tool_cases.json")
RESULTS = Path(__file__).with_name("results")
LOOKUPS = 2


def spec(tool: Any) -> ToolSpec:
    function = convert_to_openai_tool(tool)["function"]
    return ToolSpec(
        function["name"], function.get("description", ""), function.get("parameters", {})
    )


def pick(ctx: Any, message: str) -> list[str]:
    """The tools the lead calls, in order, until one that isn't find_tools."""
    # create_app hands these over in the app; the eval builds no app.
    app_commands.register({name: e for m in MODULES for name, e in m.commands.items()})
    built = tools.build_tools(ctx, "eval", tools.RunControl())
    by_name = {tool.name: tool for tool in built}
    shown = tools.shown_for("session", False) or frozenset(by_name)
    offered = [spec(by_name[name]) for name in sorted(shown | {"find_tools"}) if name in by_name]
    layers = knowledge.layers_for(
        ctx, "session", message, tools=list(by_name), scratch="your scratch folder"
    )
    others = tools.other_tools(list(by_name), shown)
    if others:
        layers.append(Layer("Your other tools", others))
    messages = [Message("user", message)]
    picked: list[str] = []
    for _ in range(LOOKUPS + 1):
        done = gateway.call_model(
            ctx, agent="eval", session=None, layers=layers, messages=messages, tools=offered
        )
        if not done.tool_calls:
            picked.append("(no tool)")
            return picked
        call = done.tool_calls[0]
        picked.append(call.name)
        if call.name != "find_tools":
            return picked
        query = str(call.arguments.get("query", ""))
        answer = tools.find([tool for tool in built if tool.name != "find_tools"], query)
        found = {
            line.split(":")[0].removeprefix("- ")
            for line in answer.splitlines()
            if line.startswith("- ")
        }
        offered += [
            spec(by_name[name])
            for name in sorted(found)
            if name in by_name and name not in {s.name for s in offered}
        ]
        messages += [
            Message("assistant", "", [ToolCall(call.id, call.name, call.arguments)]),
            Message("tool", answer, tool_call_id=call.id),
        ]
    return picked


def graded(picked: list[str], expect: list[str]) -> bool:
    chosen = next((name for name in picked if name != "find_tools"), None)
    return chosen in expect


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--runs", default="6 Luna:light", help='Model:effort pairs, e.g. "6 Luna:light"'
    )
    parser.add_argument("--repeat", type=int, default=1, choices=range(1, 6))
    parser.add_argument(
        "--only", nargs="*", default=[], help="Only cases whose id has one of these words."
    )
    parser.add_argument("--budget", type=int, default=400_000, help="Most tokens a run may use.")
    options = parser.parse_args()
    cases = json.loads(CASES.read_text())["cases"]
    if options.only:
        cases = [c for c in cases if any(word in c["id"] for word in options.only)]
    report = []
    for pair in options.runs.split(","):
        model, _, effort = pair.strip().partition(":")
        effort = effort.strip().lower() or "light"
        if effort not in ("light", "medium"):
            raise SystemExit("Agents run at light or medium. High is only for the judge.")
        with scratch.scratch_home() as (ctx, _home):
            identifier, name = scratch.resolve(ctx, model.strip())
            scratch.use_model(identifier, effort)
            before = scratch.plan_usage()
            first = scratch.last_call(ctx)
            rows = []
            print(f"\n{name} at {effort}")
            for case in cases:
                used = scratch.tokens_since(ctx, first)
                if used["input"] + used["output"] >= options.budget:
                    print(f"  stopped at the budget of {options.budget:,} tokens")
                    break
                tries = [pick(ctx, case["message"]) for _ in range(options.repeat)]
                passed = all(graded(t, case["expect"]) for t in tries)
                rows.append({**case, "picks": tries, "passed": passed})
                chain = " / ".join(" > ".join(t) for t in tries)
                print(f"  {'PASS' if passed else 'FAIL'} {case['id']}: {chain}")
            used = scratch.tokens_since(ctx, first)
            report.append({
                "model": name, "effort": effort, "passed": sum(r["passed"] for r in rows),
                "cases": len(rows), "tokens": used,
                "plan_used": scratch.used_percent(before, scratch.plan_usage()), "results": rows,
            })  # fmt: skip
            print(
                f"  {report[-1]['passed']}/{len(rows)} passed,"
                f" {used['input'] + used['output']:,} tokens,"
                f" plan used: {scratch.describe(report[-1]['plan_used']) or 'not reported'}"
            )
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{datetime.now(UTC):%Y-%m-%d-%H%M}-tools.json"
    out.write_text(json.dumps({"time": datetime.now(UTC).isoformat(), "runs": report}, indent=1))
    print(f"Saved {out}")
    sys.exit(0 if all(r["passed"] == r["cases"] for r in report) else 1)


if __name__ == "__main__":
    main()
