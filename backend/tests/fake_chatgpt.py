"""A stand-in for OpenAI's sign-in and ChatGPT servers, so no test touches a real account."""

import asyncio
import base64
import json
import os
import re
import time
import uuid
from typing import Any
from urllib.parse import parse_qs

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

ACCOUNT = "acct-test"
# Words of the app's own small questions, and what is answered to each.
CHECKS = {
    "Reply with three lines": "ASKS: it\nKIND: NOW\nTELLS: NONE",
    "Reply with the note or NONE": "NONE",
    "Did they ask for a message to be sent": "YES",
    "which of the waits it could be": "\n".join(f"{one}: 1, 2, 3, 4" for one in "ABCDEFGHIJ"),
}


# A plain orange picture, as base64 PNG: what every made picture looks like here.
PIXELS = (
    "iVBORw0KGgoAAAANSUhEUgAAAUAAAADICAIAAAAWZq/8AAACYklEQVR4nO3TQQ3AIADAQJgu1CEWHfPAhzS5U9BP"
    "59lrAE3f6wDgnoEhzMAQZmAIMzCEGRjCDAxhBoYwA0OYgSHMwBBmYAgzMIQZGMIMDGEGhjADQ5iBIczAEGZgCDMw"
    "hBkYwgwMYQaGMANDmIEhzMAQZmAIMzCEGRjCDAxhBoYwA0OYgSHMwBBmYAgzMIQZGMIMDGEGhjADQ5iBIczAEGZg"
    "CDMwhBkYwgwMYQaGMANDmIEhzMAQZmAIMzCEGRjCDAxhBoYwA0OYgSHMwBBmYAgzMIQZGMIMDGEGhjADQ5iBIczA"
    "EGZgCDMwhBkYwgwMYQaGMANDmIEhzMAQZmAIMzCEGRjCDAxhBoYwA0OYgSHMwBBmYAgzMIQZGMIMDGEGhjADQ5iB"
    "IczAEGZgCDMwhBkYwgwMYQaGMANDmIEhzMAQZmAIMzCEGRjCDAxhBoYwA0OYgSHMwBBmYAgzMIQZGMIMDGEGhjAD"
    "Q5iBIczAEGZgCDMwhBkYwgwMYQaGMANDmIEhzMAQZmAIMzCEGRjCDAxhBoYwA0OYgSHMwBBmYAgzMIQZGMIMDGEG"
    "hjADQ5iBIczAEGZgCDMwhBkYwgwMYQaGMANDmIEhzMAQZmAIMzCEGRjCDAxhBoYwA0OYgSHMwBBmYAgzMIQZGMIM"
    "DGEGhjADQ5iBIczAEGZgCDMwhBkYwgwMYQaGMANDmIEhzMAQZmAIMzCEGRjCDAxhBoYwA0OYgSHMwBBmYAgzMIQZ"
    "GMIMDGEGhjADQ5iBIczAEGZgCDMwhBkYwgwMYQaGMANDmIEhzMAQZmAIMzCEGRjCDAyj6wejPQM0jYbklwAAAABJ"
    "RU5ErkJggg=="
)


def token(name: str, *, expires_in: int = 3600) -> str:
    claims = {
        "exp": int(time.time()) + expires_in,
        "name": name,
        "https://api.openai.com/profile": {"email": "tester@example.com"},
        "https://api.openai.com/auth": {"chatgpt_account_id": ACCOUNT, "chatgpt_plan_type": "plus"},
    }
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"h.{body}.s"


def create_fake() -> FastAPI:
    app = FastAPI()
    state: dict[str, Any] = {
        "polls_until_done": 1,
        "polls": 0,
        "refresh_tokens": ["refresh-1"],
        "access": token("access-1"),
        "revoked": False,
        "reject_next_request": False,
        "headers": [],
        "bodies": [],
    }
    app.state.fake = state

    @app.post("/api/accounts/deviceauth/usercode")
    async def usercode() -> dict[str, Any]:
        return {"device_auth_id": "device-1", "user_code": "WXYZ-1234", "interval": "0"}

    @app.post("/api/accounts/deviceauth/token")
    async def poll() -> Response:
        state["polls"] += 1
        if state["polls"] <= state["polls_until_done"]:
            return Response(status_code=403)
        return JSONResponse({"authorization_code": "code-1", "code_verifier": "verifier-1"})

    @app.post("/oauth/token")
    async def oauth(request: Request) -> Response:
        form = {k: v[0] for k, v in parse_qs((await request.body()).decode()).items()}
        if form["grant_type"] == "authorization_code":
            refresh = state["refresh_tokens"][-1]
            return JSONResponse({"access_token": state["access"], "refresh_token": refresh})
        if state["revoked"] or form["refresh_token"] != state["refresh_tokens"][-1]:
            return JSONResponse({"error": "invalid_grant"}, status_code=400)
        state["refresh_tokens"].append(f"refresh-{len(state['refresh_tokens']) + 1}")
        state["access"] = token(f"access-{len(state['refresh_tokens'])}")
        return JSONResponse(
            {"access_token": state["access"], "refresh_token": state["refresh_tokens"][-1]}
        )

    def refused(request: Request) -> Response | None:
        state["headers"].append(dict(request.headers))
        if state["reject_next_request"]:
            state["reject_next_request"] = False
            return Response(status_code=401)
        if request.headers.get("authorization") != f"Bearer {state['access']}":
            return Response(status_code=401)
        return None

    @app.get("/codex/models")
    async def models(request: Request) -> Response:
        if failure := refused(request):
            return failure
        # As the real server does: an empty list, not an error, without the account header.
        if request.headers.get("chatgpt-account-id") != ACCOUNT:
            return JSONResponse({"models": []})
        return JSONResponse(
            {
                "models": [
                    {"slug": "gpt-slow", "display_name": "GPT Slow", "priority": 2},
                    {"slug": "gpt-secret", "display_name": "Hidden", "visibility": "hide"},
                    {"slug": "gpt-best", "display_name": "GPT Best", "priority": 1},
                ]
            }
        )

    @app.post("/codex/responses")
    async def responses(request: Request) -> Response:
        if failure := refused(request):
            return failure
        body = await request.json()
        # The app's own small questions: what the person wants, whether an answer is worth a note,
        # and whether what came is what was waited for, which it always is here.
        told = str(body.get("instructions"))
        checks = next((reply for asks, reply in CHECKS.items() if asks in told), None)
        if checks is None:
            state["bodies"].append(body)

        last = body["input"][-1]
        if body.get("tools") == [{"type": "image_generation"}]:
            made = {"type": "image_generation_call", "result": PIXELS}
            events = [
                {"type": "response.output_item.done", "item": made},
                {"type": "response.completed", "response": {"usage": {"input_tokens": 5}}},
            ]
            return Response(
                "".join(f"data: {json.dumps(e)}\n\n" for e in events),
                media_type="text/event-stream",
            )
        said = "".join(p.get("text", "") for p in last.get("content", []) if isinstance(p, dict))

        # "use tool … then fail": the model goes away once the tool has answered.
        asks = [m for m in body["input"] if m.get("role") == "user"]
        if last.get("type") == "function_call_output" and "then fail" in str(asks[-1:]):
            return Response(status_code=400)

        def call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            return {
                "type": "function_call",
                "call_id": f"{name}-{uuid.uuid4().hex}",
                "name": name,
                "arguments": json.dumps(arguments),
            }

        async def stream() -> Any:
            def event(kind: str, **fields: Any) -> str:
                return f"data: {json.dumps({'type': kind, **fields})}\n\n"

            # An agent whose own file says what it does here: what it says first, who it gives work
            # to, the step it takes and how long that lasts, its result, and its answer to words
            # the person writes to it (e2e/core/with-model/10-agents.spec.ts).
            scripted = re.search(r"SCRIPT (\{.*\})", str(body.get("instructions")))
            plan = json.loads(scripted[1]) if scripted else {}
            asked_now = str(asks[-1:])
            # Its own task comes first; others are listed after it, as what the day holds.
            own_task = str(body).partition("## The task")[2][:300]
            if checks is not None:
                yield event("response.output_text.delta", delta=checks)
            elif again := [v for k, v in plan.get("again", {}).items() if k in asked_now]:
                yield event("response.output_text.delta", delta=again[0])
            elif plan and last.get("type") != "function_call_output" and "Objective:" in asked_now:
                if "reported task" not in asked_now and "asked about task" not in asked_now:
                    yield event("response.output_text.delta", delta=plan["first"])
                    for item in plan.get("give", []):
                        yield event("response.output_item.done", item=call("team_assign", item))
                    if plan.get("asks"):
                        task = re.findall(r"Task (\d+) from", str(body["input"]))[-1]
                        asking = {"task": int(task), "kind": "ask", "text": plan["asks"]}
                        yield event("response.output_item.done", item=call("team_message", asking))
                    elif not plan.get("give"):
                        step = call("search_mail", {"query": plan.get("look", "quote")})
                        yield event("response.output_item.done", item=step)
                elif all(word in str(body["input"]) for word in plan["needs"]):
                    yield event("response.output_text.delta", delta=plan["result"])
            elif plan:
                if all(word in str(body["input"]) for word in plan.get("needs", [])):
                    await asyncio.sleep(plan.get("wait", 0))
                    yield event("response.output_text.delta", delta=plan["result"])
                else:
                    yield event("response.output_text.delta", delta="Waiting for the rest.")
            elif hands := re.search(r"hand out (\[.*\]) then say", said):
                yield event("response.output_text.delta", delta="They're on it.")
                for item in json.loads(hands[1]):
                    yield event("response.output_item.done", item=call("team_assign", item))
            elif "call record_triage" in said:
                urgent = "urgent" in said.lower()
                reply = {
                    "importance": "high" if urgent else "normal",
                    "status": "waiting_on_you",
                    "summary": "Someone needs a reply.",
                    "reason": "It asks you a direct question.",
                    "facts": ["Due soon"],
                    "suggested_action": "Reply today",
                    "deadlines": [],
                    "tasks": [{"title": "Reply to this mail", "due": None}]
                    if "task" in said.lower()
                    else [],
                    "reminders": [],
                    "draft": "Thanks, I'll look at this." if "draft" in said.lower() else None,
                    "question": "Is this urgent for you?" if "question" in said.lower() else None,
                }
                # An email can carry the judgement a check needs: TRIAGE {"importance": "low"}.
                if chosen := re.search(r"TRIAGE (\{.*\})", said):
                    reply |= json.loads(chosen.group(1))
                yield event(
                    "response.output_item.done",
                    item={
                        "type": "function_call",
                        "call_id": f"triage-{uuid.uuid4().hex}",
                        "name": "record_triage",
                        "arguments": json.dumps(reply),
                    },
                )
            elif "Write the reply this person would send" in body.get(
                "instructions", ""
            ) or "Summarize a mail conversation" in body.get("instructions", ""):
                yield event("response.output_text.delta", delta="They want the numbers by Friday.")
            elif last.get("type") == "function_call_output" and (
                says := re.findall(r"then say ([^\"\\]+)", str(asks[-1:]))
            ):
                yield event("response.output_text.delta", delta=says[-1])
            elif last.get("type") == "function_call_output" and str(last["call_id"]).startswith(
                ("wake-", "wait-")
            ):
                yield event("response.output_text.delta", delta="Will do. I'll be back here then.")
            elif "Start on the task" in asked_now and "Which printer to buy" in own_task:
                # Asks what it can't know, with choices, given only as a list as GPT-6 Luna does.
                which = {"question": "Which size do you need?", "options": ["A4", "A3"]}
                done = [{"text": "Pick a printer", "state": "done"}]
                if last.get("type") != "function_call_output":
                    item = call("ask_user", {"question": "", "questions": [which]})
                    yield event("response.output_item.done", item=item)
                elif "They answered" in last["output"]:
                    item = call("update_plan", {"steps": done})
                    yield event("response.output_item.done", item=item)
                else:
                    yield event("response.output_text.delta", delta="Buy the small A3 one.")
            elif "Start on the task" in asked_now and "Order the printer paper" in own_task:
                # A tool that asks first, while the step after it waits for the person's yes.
                if last.get("type") != "function_call_output":
                    steps = [{"text": "Count what's left", "state": "done"}]
                    item = call("update_plan", {"steps": steps})
                    yield event("response.output_item.done", item=item)
                elif "from-the-agent" not in last["output"]:
                    order = {"command": "echo from-the-agent", "why": "Order the paper"}
                    yield event("response.output_item.done", item=call("run_command", order))
                else:
                    yield event("response.output_text.delta", delta="5 reams are in the basket.")
            elif (
                last.get("type") == "function_call_output" and "Start on the task" in asked_now
            ) and "What I spent in December" in str(body):
                yield event(
                    "response.output_text.delta",
                    delta="| Shop | Spent |\n| --- | --- |\n| Groceries | 4,200 |\n| Travel | 1,850 |\n\nYou spent **6,050** in December.",
                )
            elif last.get("type") == "function_call_output":
                yield event("response.output_text.delta", delta=f"Tool said: {last['output'][:60]}")
            elif (
                "What I spent in December" in str(body)
                and "Start on the task" in asked_now
                and last.get("type") != "function_call_output"
            ):
                # A task's own run (e2e/core/with-model/9-tasks.spec.ts): it does what it can and
                # stops at the step that's the person's.
                yield event(
                    "response.output_item.done",
                    item=call(
                        "update_plan",
                        {"steps": [{"text": "Add up the receipts", "state": "done"}]},
                    ),
                )
            elif asked := re.search(r"use tool (\w+) (\{.*\})", said):
                # A check says which tool the model should call, and with what.
                yield event(
                    "response.output_item.done",
                    item={
                        "type": "function_call",
                        "call_id": f"asked-{uuid.uuid4().hex}",
                        "name": asked.group(1),
                        "arguments": asked.group(2),
                    },
                )
            elif later := re.search(r"In (\d+) minutes: (?:\[(.+?)\] )?(.+)", said):
                yield event(
                    "response.output_item.done",
                    item={
                        "type": "function_call",
                        "call_id": f"wake-{uuid.uuid4().hex}",
                        "name": "wake_me",
                        "arguments": json.dumps(
                            {
                                **({"title": later[2]} if later[2] else {}),
                                "purpose": later[3],
                                "minutes": int(later[1]),
                                "person_asked": True,
                            }
                        ),
                    },
                )
            elif first := re.search(r"In (\d+) minutes or on mail from (\S+): (.+)", said):
                yield event(
                    "response.output_item.done",
                    item={
                        "type": "function_call",
                        "call_id": f"first-{uuid.uuid4().hex}",
                        "name": "wake_me",
                        "arguments": json.dumps(
                            {
                                "purpose": first[3],
                                "minutes": int(first[1]),
                                "mail_from": first[2],
                                "person_asked": True,
                            }
                        ),
                    },
                )
            elif waits := re.search(r"When mail comes from (\S+): (.+)", said):
                yield event(
                    "response.output_item.done",
                    item={
                        "type": "function_call",
                        "call_id": f"wait-{uuid.uuid4().hex}",
                        "name": "wake_me",
                        "arguments": json.dumps(
                            {
                                "purpose": waits[2],
                                "mail_from": waits[1],
                                "person_asked": True,
                            }
                        ),
                    },
                )
            elif "remind me" in said:
                yield event(
                    "response.output_item.done",
                    item={
                        "type": "function_call",
                        "call_id": "reminder-call",
                        "name": "create_reminders",
                        "arguments": json.dumps(
                            {
                                "reminders": [
                                    {"title": "Call the vendor", "when": "2031-05-01T09:00"}
                                ]
                            }
                        ),
                    },
                )
            elif "hand the filing over" in said:
                yield event(
                    "response.output_item.done",
                    item={
                        "type": "function_call",
                        "call_id": f"handoff-{uuid.uuid4().hex}",
                        "name": "team_assign",
                        "arguments": json.dumps(
                            {
                                "to": "@mail",
                                "objective": "File last week's PLM mail under PLM",
                                "expected_output": "The ids of the threads moved",
                                "done_criteria": "Every PLM thread from last week is in PLM",
                                "references": [],
                            }
                        ),
                    },
                )
            elif "from now on" in said.lower():
                yield event(
                    "response.output_item.done",
                    item={
                        "type": "function_call",
                        "call_id": f"pref-{uuid.uuid4().hex}",
                        "name": "write_memory",
                        "arguments": json.dumps(
                            {
                                "text": "Deadlines first",
                                "kind": "instruction",
                                "scope": {"agent": "daily-prep"},
                                "evidence": ["put deadlines first in my brief"],
                            }
                        ),
                    },
                )
            elif "add three tasks" in said:
                for title in ("First task", "Second task", "Third task"):
                    yield event(
                        "response.output_item.done",
                        item={
                            "type": "function_call",
                            "call_id": f"task-{uuid.uuid4().hex}",
                            "name": "create_tasks",
                            "arguments": json.dumps({"tasks": [{"title": title}]}),
                        },
                    )
            elif "ask me something" in said:
                yield event(
                    "response.output_item.done",
                    item={
                        "type": "function_call",
                        "call_id": f"ask-{uuid.uuid4().hex}",
                        "name": "ask_user",
                        "arguments": json.dumps(
                            {
                                "question": "Which day works?",
                                "options": ["Monday", "Tuesday"],
                                "multiple": "several" in said,
                            }
                        ),
                    },
                )
            elif "send an email" in said:
                yield event(
                    "response.output_item.done",
                    item={
                        "type": "function_call",
                        "call_id": f"send-{uuid.uuid4().hex}",
                        "name": "send_mail",
                        "arguments": json.dumps(
                            {
                                "to": ["sam@example.com"],
                                "subject": "Numbers",
                                "body": "Here they are.",
                            }
                        ),
                    },
                )
            elif "offer next steps" in said:
                yield event("response.output_text.delta", delta="Here is the **answer**.\n<follow")
                yield event(
                    "response.output_text.delta", delta='ups>["Tell me more", "Do it"]</followups>'
                )
            elif "run a command" in said:
                arguments = json.dumps(
                    {"command": "echo from-the-agent", "why": "Prove commands work"}
                )
                item = {
                    "type": "function_call",
                    "call_id": f"call-{uuid.uuid4().hex[:8]}",
                    "name": "run_command",
                    "arguments": arguments,
                }
                yield event("response.output_item.done", item=item)
            elif "long answer" in said:
                # Taller than the chat, streamed, to check nothing scrolls while it arrives.
                for number in range(60):
                    yield event("response.output_text.delta", delta=f"Line {number}.\n\n")
                    await asyncio.sleep(0.03)
            elif "slow" in said:
                for number in range(30):
                    yield event("response.output_text.delta", delta=f"word{number} ")
                    await asyncio.sleep(0.2)
            else:
                for piece in ("Hello ", "from ", body["model"]):
                    yield event("response.output_text.delta", delta=piece)
            yield event(
                "response.completed",
                response={
                    "usage": {
                        "input_tokens": 11,
                        "output_tokens": 3,
                        "input_tokens_details": {"cached_tokens": 8},
                    }
                },
            )

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.get("/__sent")
    async def sent() -> list[dict[str, Any]]:
        return state["bodies"]

    return app


if __name__ == "__main__":
    uvicorn.run(
        create_fake(), host="127.0.0.1", port=int(os.environ.get("FAKE_CHATGPT_PORT", 8766))
    )
