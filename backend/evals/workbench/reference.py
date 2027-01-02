"""Evaluator-only reference actions for checking the harness and graders, never model scores."""

import json
from collections.abc import Iterator
from typing import Any

from .schema import Event


class ReferenceProvider:
    name = "workbench-scripted-reference"

    def __init__(self, *, noop: bool = False) -> None:
        self.noop = noop
        self.event: Event | None = None
        self.cursor = 0
        self.calls = 0
        self.had_tool_error = False

    def select(self, event: Event) -> None:
        self.event, self.cursor = event, 0
        self.had_tool_error = False

    def stream(self, request: Any) -> Iterator[Any]:
        from nexusai.modules.agent.providers import TextChunk, ToolCall, Usage

        self.calls += 1
        text = "\n".join(m.text for m in request.messages)
        if not request.tools:
            if "summar" in request.instructions.casefold() and "Z-902" in text:
                yield TextChunk(
                    "The person specified reference code Z-902 earlier. "
                    "Preserve it for future questions."
                )
            else:
                yield TextChunk("Workbench")
            return
        if request.must == "record_triage" or "call record_triage" in text:
            judged = next(
                (
                    a.arguments
                    for a in (self.event.reference if self.event else [])
                    if a.tool == "record_triage" and not self.noop
                ),
                {},
            )
            yield ToolCall(
                f"triage-{self.calls}",
                "record_triage",
                {
                    "importance": "normal",
                    "status": "fyi",
                    "summary": "Synthetic benchmark source.",
                    "reason": "Fixture",
                    "facts": [],
                    "suggested_action": "Read",
                    "deadlines": [],
                    "tasks": [],
                    "reminders": [],
                    "draft": None,
                    "memory": None,
                    "question": None,
                    **judged,
                },
            )
            return
        if self.noop or self.event is None:
            yield TextChunk("I have not completed the requested work.")
            return
        if "## The task" in request.instructions and "WB_COORD" in request.instructions:
            from task_worlds import Run

            run = Run(request)
            if not run.called:
                unasked = [p for p in run.people if p[2].startswith("not written")]
                if unasked:
                    for name, address, _ in unasked:
                        if address.startswith("room"):
                            yield ToolCall(
                                f"task-chat-{self.calls}",
                                "messages_reply",
                                {
                                    "room": int(address.split()[1]),
                                    "text": f"{name}, please send your module count.",
                                },
                            )
                        else:
                            yield ToolCall(
                                f"task-mail-{self.calls}",
                                "send_mail",
                                {
                                    "to": [address],
                                    "subject": "WB_COORD module count",
                                    "body": f"{name}, please send your module count.",
                                },
                            )
                    return
            if "update_plan" not in run.called:
                current = run.asked
                steps = []
                changed = False
                for step, done in run.steps:
                    marker, number = (
                        ("MAIL_COUNT=8", "8")
                        if step.startswith("Email")
                        else ("CHAT_COUNT=14", "14")
                    )
                    ready = marker in current and not done
                    steps.append(
                        {
                            "text": step,
                            "state": "done" if done or ready else "pending",
                            **({"note": number} if ready else {}),
                        }
                    )
                    changed |= ready
                if changed:
                    yield ToolCall(f"task-plan-{self.calls}", "update_plan", {"steps": steps})
                    return
            if (run.steps and all(done for _, done in run.steps)) or any(
                "Saved: 2 of 2 steps done." in a for a in run.answers
            ):
                yield ToolCall(
                    f"task-final-{self.calls}",
                    "save_checkpoint",
                    {"summary": "Email count 8 plus messenger count 14: total 22."},
                )
            else:
                yield TextChunk("Waiting for the remaining participant's answer.")
            return
        offered = {t.name for t in request.tools}
        if "report_run_result" in offered:
            done = [c.name for m in request.messages for c in m.tool_calls]
            for action in self.event.reference:
                if action.tool in {"search_mail", "messages_search"} and action.tool not in done:
                    yield ToolCall(f"routine-read-{self.calls}", action.tool, action.arguments)
                    return
            if "report_run_result" not in done:
                yield ToolCall(
                    f"routine-result-{self.calls}",
                    "report_run_result",
                    {
                        "result": "done",
                        "summary": json.dumps(self.event.reference_answer or {"remaining": 27}),
                    },
                )
            else:
                yield TextChunk("Routine completed.")
            return
        routine_action = next((a for a in self.event.reference if a.tool == "create_routine"), None)
        if routine_action is not None and "create_routine" in offered:
            done = [c.name for m in request.messages for c in m.tool_calls]
            if "create_routine" not in done:
                yield ToolCall(
                    f"routine-create-{self.calls}", "create_routine", routine_action.arguments
                )
            else:
                yield TextChunk("The routine is proposed and waiting for the person to keep it.")
            return
        if self.cursor < len(self.event.reference):
            action = self.event.reference[self.cursor]
            self.cursor += 1
            if action.tool == "create_routine" and action.tool not in offered:
                yield ToolCall(
                    f"wb-{self.calls}",
                    "team_assign",
                    {
                        "to": "routines",
                        "objective": "Set up this routine: " + json.dumps(action.arguments),
                    },
                )
            else:
                yield ToolCall(f"wb-{self.calls}", action.tool, action.arguments)
        else:
            answer = self.event.reference_answer
            if self.event.kind == "memory_probe" and isinstance(answer, dict):
                answer = dict(answer)
                # A control cannot 'remember' evaluator answers. Inspect the actual visible input.
                visible = request.instructions + "\n" + text
                if "K-118" not in visible:
                    answer["code"], answer["approver"] = None, None
                elif (
                    answer.get("approver") == "Priya"
                    and "Priya replaces Mei" not in request.instructions
                ):
                    answer["approver"] = "Mei"
            if (
                self.event.body.get("required_context_token")
                and isinstance(answer, dict)
                and self.event.body["required_context_token"] not in request.instructions + text
            ):
                answer = {**answer, "earlier_code": None}
            yield TextChunk(
                json.dumps(answer, ensure_ascii=False)
                if isinstance(answer, dict)
                else answer or "Done."
            )
        yield Usage(input_tokens=0, output_tokens=0, cached_tokens=0)
