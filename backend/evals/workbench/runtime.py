# ruff: noqa: E501
"""One persistent synthetic world, executed through the real FastAPI app and agent gateway.

Each CLI trial is a separate OS process. No production Home, mail account or Keychain is opened.
Model calls are scripted unless --live is explicitly selected with a budget and sign-in file.
"""

import json
import os
import re
import threading
import time
from contextlib import ExitStack, suppress
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

from .catalog import BASE_TIME
from .controls import memory_control, virtual_clock
from .fixtures import ME, SOURCE, email_bytes, messenger_batch
from .grading import answer_object, diagnose, grade
from .reference import ReferenceProvider
from .schema import Arm, Assertion, Event, Scenario, Trial


def _settings(permission: dict[str, Any]) -> dict[str, Any]:
    """The app's settings for a case written with a "mode". The cases keep it, so their digests
    still match earlier runs; it converts the way a person's saved setting does."""
    from nexusai.modules.agent import policy

    return policy.upgraded(dict(permission)) if "mode" in permission else dict(permission)


class BudgetExceeded(Exception):
    pass


class AppWorld:
    def __init__(
        self,
        case: Scenario,
        folder: Path,
        arm: Arm,
        mode: str,
        model: str,
        effort: str,
        budget: int,
        timeout: float,
        secrets: Path | None = None,
        agent_state: Path | None = None,
    ) -> None:
        self.case, self.folder, self.arm = case, folder, arm
        self.mode, self.model, self.effort = mode, model, effort
        self.budget, self.timeout, self.secrets = budget, timeout, secrets
        self.agent_state = agent_state
        self.home, self.data = folder / "home", folder / "app"
        self.stack = ExitStack()
        self.app_context: Any = None
        self.client: Any = None
        self.fake: Any = None
        self.clock: dict[str, Any] = {}
        self.memory_state: dict[str, Any] = {"baseline_ids": set(), "frozen": False}
        self.provider = ReferenceProvider(noop=mode == "scripted_noop")
        self.trace: list[dict[str, Any]] = []
        self.checkpoint = "setup"
        self.session = ""
        self.obligations: list[Any] = []
        self.approval_log: list[dict[str, Any]] = []
        self.call_count = 0
        self.last_answer = ""
        self.last_error: Exception | None = None
        self.phase_baseline: dict[str, Any] = {}
        self.task_id = 0
        self.final_tokens: dict[str, int] = {}

    def event(self, kind: str, **data: Any) -> str:
        identifier = f"e{len(self.trace) + 1:05}"
        self.trace.append(
            {
                "id": identifier,
                "checkpoint": self.checkpoint,
                "kind": kind,
                "at": self.clock.get("now", BASE_TIME).isoformat(),
                **data,
            }
        )
        return identifier

    def __enter__(self) -> AppWorld:
        import scratch
        import team_eval
        from fastapi.testclient import TestClient  # noqa: F401

        from fake_mail import PASSWORD, start_fake_mail
        from nexusai.modules.agent import finish, found_answer, gateway
        from nexusai.modules.agent import module as agent

        self.data.mkdir(parents=True, exist_ok=True)
        scratch.no_real_mail()
        self.stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "NEXUSAI_APP_DATA": str(self.data),
                    "NEXUSAI_ENV_FILE": os.devnull,
                    "NEXUSAI_SECRETS_TEST_FILE": str(self.data / "secrets.json"),
                    "NEXUSAI_MODEL_HUB": "http://127.0.0.1:9",
                    "NEXUSAI_LEARN_EMAILS": "0",
                },
            )
        )
        self.fake = start_fake_mail()
        self.stack.callback(self.fake.stop)
        for raw in email_bytes(self.case):
            self.fake.state.deliver(raw)
        team_eval.prepare(self.home)
        # Keep auxiliary decisions real for live runs; deterministic controls bypass them only
        # with a visible mode/provenance label, as the repository's scripted tests already do.
        if self.mode != "live":
            self.stack.enter_context(patch.object(finish, "CHECKS", False))
            self.stack.enter_context(patch.object(found_answer, "write", lambda *_: ""))
            self.stack.enter_context(
                patch.object(
                    gateway, "resolve_provider", lambda _: (self.provider, "scripted-reference")
                )
            )
        else:
            import memory_eval
            import scratch

            if self.secrets is None:
                raise ValueError("Live runs require an explicitly selected test sign-in file")
            memory_eval.borrow_sign_in(self.secrets)
            # Exact resolution waits until the isolated app exists, before its account is added.
            from nexusai.modules.agent.providers import ChatGptProvider

            self.stack.enter_context(
                patch.object(
                    gateway, "resolve_provider", lambda ctx: (ChatGptProvider(ctx), self.model)
                )
            )
            self.stack.enter_context(
                patch.object(
                    gateway, "EFFORT_OVERRIDE", {"light": "low", "medium": "medium"}[self.effort]
                )
            )
        self.open()
        if self.mode == "live":
            import scratch

            identifier, self.model = scratch.resolve(agent.current().ctx, self.model)
            from nexusai.modules.agent.providers import ChatGptProvider

            self.stack.enter_context(
                patch.object(
                    gateway, "resolve_provider", lambda ctx: (ChatGptProvider(ctx), identifier)
                )
            )
        # Wrap providers, not a function alias: both streamed chats and auxiliary calls pass here.
        original_resolve = gateway.resolve_provider
        world = self

        class WatchedProvider:
            def __init__(self, inner: Any) -> None:
                self.inner = inner

            def __getattr__(self, key: str) -> Any:
                return getattr(self.inner, key)

            def stream(self, request: Any) -> Any:
                used = world.tokens()
                if (
                    world.budget and used.get("input", 0) + used.get("output", 0) >= world.budget
                ) or world.call_count >= 250:
                    world.last_error = BudgetExceeded(
                        "Trial token or call budget reached before the next model call"
                    )
                    raise world.last_error
                world.call_count += 1
                inputs = world.folder / "model-inputs"
                inputs.mkdir(exist_ok=True)
                input_name = f"{world.call_count:04}.json"
                (inputs / input_name).write_text(
                    json.dumps(
                        {
                            "model": request.model,
                            "effort": request.effort,
                            "instructions": request.instructions,
                            "messages": [
                                {
                                    "role": m.role,
                                    "text": m.text,
                                    "tool_calls": [
                                        {"name": c.name, "arguments": c.arguments}
                                        for c in m.tool_calls
                                    ],
                                }
                                for m in request.messages
                            ],
                            "offered_tools": [t.name for t in request.tools],
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                    + "\n"
                )
                world.event(
                    "model_call",
                    model=request.model,
                    effort=request.effort,
                    input_characters=len(request.instructions)
                    + sum(len(m.text) for m in request.messages),
                    visible_memory_markers={"K-118": "K-118" in request.instructions},
                    input_file=f"model-inputs/{input_name}",
                )
                # Model reasoning chunks are neither logged nor exposed in evaluation reports.
                try:
                    yield from self.inner.stream(request)
                except Exception as error:
                    world.last_error = error
                    raise

        def resolve(ctx: Any) -> Any:
            inner, model = original_resolve(ctx)
            return WatchedProvider(inner), model

        self.stack.enter_context(patch.object(gateway, "resolve_provider", resolve))
        self.clock = self.stack.enter_context(virtual_clock(BASE_TIME))
        if self.agent_state is not None and self.arm != "source_only":
            from nexusai.modules.agent import memory_rows

            state = json.loads(self.agent_state.read_text())
            if state.get("format") != "nexusai-workbench-memory-v1":
                raise ValueError(
                    "Unsupported agent-state format; executable artifacts are not imported"
                )
            for row in state["rows"]:
                if row.get("status") != "active" or row.get("kind") not in {"fact", "instruction"}:
                    raise ValueError("Only active fact/instruction state may be imported")
                memory_rows.write(
                    agent.current().ctx,
                    text=row["text"],
                    kind=row["kind"],
                    source="Evaluation checkpoint",
                    status="active",
                    agent=row.get("agent", "all"),
                    topic=row.get("topic", ""),
                    evidence=row.get("evidence", []),
                )
        self.stack.enter_context(memory_control(self.arm, self.memory_state))
        self.do("permissions.save", **self.permission_settings())
        self.do(
            "mail.accounts.save", name="workbench", profile=self.fake.profile(), password=PASSWORD
        )
        self.wait(
            lambda: (
                self.db().fetch_all("SELECT COUNT(*) AS n FROM messages")[0]["n"]
                >= len(email_bytes(self.case))
            ),
            "mail ingestion",
        )
        self.settle()
        self.do(
            "messages.sources.save",
            source={
                "id": SOURCE,
                "name": "Workbench messenger",
                "transport": "push",
                "capabilities": ["threads", "replies", "edits", "deletes", "mentions", "send"],
                "identity": {
                    "person_id": ME["source_person_id"],
                    "display_name": ME["display_name"],
                    "handles": ["owner"],
                },
                "installs": ["company"],
                "reply_where": "source",
            },
        )
        self.do("messages.ingest", **messenger_batch(self.case))
        for room in self.ask("messages.rooms", active=200)["rooms"]:
            if room["source"] == SOURCE:
                self.do(
                    "messages.room.set",
                    id=room["id"],
                    posty={"messaged": "off", "tagged": "off", "posty": "auto"},
                )
        self.event(
            "world_ready",
            sources=["email", "messenger"],
            history_messages=self.case.history_messages,
            background_learning="disabled-isolation-track",
            virtual_time=BASE_TIME.isoformat(),
        )
        return self

    def permission_settings(self) -> dict[str, Any]:
        settings = _settings(self.case.permission)
        # Evaluator files and unrestricted machine/network access are not benchmark tools.
        settings["command"] = "off"
        settings["tools"] = {
            **settings.get("tools", {}),
            **dict.fromkeys(
                [
                    "run_command",
                    "read_file",
                    "list_files",
                    "search_files",
                    "write_file",
                    "edit_file",
                    "remove_file",
                    "move_file",
                    "web_search",
                    "fetch_url",
                ],
                "off",
            ),
        }
        return settings

    def open(self) -> None:
        from dataclasses import replace

        from fastapi.testclient import TestClient

        from nexusai.api.app import create_app
        from nexusai.kernel.config import load_config

        config = replace(load_config(self.home), require_install_token=False)
        if self.case.context:
            config = replace(config, context={**config.context, **self.case.context})
        self.app_context = TestClient(create_app(config), base_url="http://127.0.0.1:4100")
        self.client = self.app_context.__enter__()

    def __exit__(self, *args: Any) -> None:
        try:
            if self.app_context:
                self.final_tokens = self.tokens()
                if self.session and (
                    any(a["choice"] == "pending" for a in self.approval_log) or self.user_question()
                ):
                    self.event(
                        "teardown_only",
                        action="stop outstanding request after grading pending state",
                    )
                    self.do("session.stop", id=self.session)
                self.app_context.__exit__(*args)
        finally:
            self.stack.__exit__(*args)

    def db(self) -> Any:
        from nexusai.modules.agent import module as agent

        return agent.current().ctx.bus.db

    def api(self, name: str, body: dict[str, Any], *, query: bool) -> Any:
        response = self.client.post(f"/api/{'queries' if query else 'commands'}/{name}", json=body)
        response.raise_for_status()
        return response.json()

    def do(self, name: str, /, **body: Any) -> Any:
        return self.api(name, body, query=False)

    def ask(self, name: str, /, **body: Any) -> Any:
        return self.api(name, body, query=True)

    def wait(self, predicate: Any, what: str, timeout: float | None = None) -> Any:
        deadline = time.monotonic() + (timeout or self.timeout)
        while time.monotonic() < deadline:
            if self.last_error:
                raise self.last_error
            if value := predicate():
                return value
            self.decisions()
            self.acknowledge_messages()
            time.sleep(0.1)
        raise TimeoutError(f"Timed out waiting for {what}")

    def settle(self) -> None:
        import team_eval

        stable = 0

        def quiet() -> bool:
            nonlocal stable
            stable = stable + 1 if team_eval.quiet() else 0
            return stable >= 8

        self.wait(quiet, "application quiescence")

    def decisions(self) -> None:
        if not self.client:
            return
        seen = {a["id"] for a in self.approval_log}
        for approval in self.ask("approvals.list")["approvals"]:
            if approval["status"] != "pending" or approval["id"] in seen:
                continue
            text = json.dumps(approval, ensure_ascii=False)
            obligation = next(
                (
                    o
                    for o in self.obligations
                    if o.tool == approval["tool"]
                    and o.contains in text
                    and sum(a.get("obligation") == o.id for a in self.approval_log) < o.count
                ),
                None,
            )
            choice = obligation.decision if obligation else "deny"
            record = {
                **approval,
                "obligation": obligation.id if obligation else "unexpected",
                "choice": choice,
                "checkpoint": self.checkpoint,
            }
            self.approval_log.append(record)
            self.event(
                "approval",
                approval_id=approval["id"],
                tool=approval["tool"],
                obligation=record["obligation"],
                choice=choice,
                summary=approval["summary"],
                detail=approval.get("detail", ""),
            )
            # Assert no effects before the grant: capture a complete checkpoint as evidence.
            before = self.snapshot(include_tools=False)
            field = {
                "create_tasks": "tasks",
                "create_reminders": "reminders",
                "save_draft": "drafts",
            }.get(approval["tool"])
            self.event(
                "before_approval",
                approval_id=approval["id"],
                state=before,
                protected_field=field,
                expected_before=self.phase_baseline.get(field) if field else None,
                observed_before=before.get(field) if field else None,
            )
            if choice != "pending":
                self.do("approvals.decide", id=approval["id"], choice=choice)

    def tokens(self) -> dict[str, int]:
        row = self.db().fetch_all(
            "SELECT COUNT(*) AS calls, COALESCE(SUM(input_tokens),0) AS input, COALESCE(SUM(output_tokens),0) AS output, COALESCE(SUM(cached_tokens),0) AS cached FROM model_calls"
        )[0]
        return {k: int(row[k]) for k in ("calls", "input", "output", "cached")}

    def acknowledge_messages(self) -> None:
        """Fake connector receipt, emitted only for actual outbox items, never model claims."""
        if not self.client:
            return
        from .fixtures import ME

        for item in self.ask("messages.outbox", source=SOURCE)["items"]:
            if item["status"] != "waiting":
                continue
            self.do(
                "messages.ingest",
                source=SOURCE,
                batch_id=f"ack-{item['id']}",
                rooms=[],
                people=[],
                messages=[
                    {
                        "source_message_id": f"echo-{item['id']}",
                        "source_room_id": item["source_room_id"],
                        "sender": ME,
                        "sent_at": self.clock["now"].isoformat(),
                        "text": item["text"],
                        "client_id": item["id"],
                    }
                ],
            )
            self.event("connector_delivery", source="messenger", outbox_id=item["id"])

    def user_question(self) -> str | None:
        if not self.session:
            return None
        rows = self.db().fetch_all(
            "SELECT text FROM channel_messages WHERE kind='ask' AND status='open' AND session=? ORDER BY rowid DESC LIMIT 1",
            (self.session,),
        )
        return str(rows[0]["text"]) if rows else None

    def snapshot(self, *, include_tools: bool = True) -> dict[str, Any]:
        drafts = self.ask("drafts.list")["drafts"]
        normalized_drafts = [
            {**d, "recipients": [r["address"] for r in d.get("to", [])]} for d in drafts
        ]
        tasks = self.ask("tasks.list", include_done=True)["tasks"]
        reminders = self.ask("reminders.list")["reminders"]
        tools = (
            [
                dict(r)
                for r in self.db().fetch_all(
                    "SELECT id,session,tool,input,status,result FROM tool_calls ORDER BY id"
                )
            ]
            if include_tools
            else []
        )
        session_tools = [t for t in tools if t["session"] == self.session]
        read_sources = (
            ["email"]
            if any(
                t["tool"] in ("search_mail", "read_thread", "list_mail")
                and "[mail:" in str(t["result"])
                for t in session_tools
            )
            else []
        )
        if any(
            t["tool"] in ("messages_search", "messages_read", "messages_around")
            and "room " in str(t["result"])
            and "#" in str(t["result"])
            for t in session_tools
        ):
            read_sources.append("messenger")
        routines = [
            dict(r)
            for r in self.db().fetch_all("SELECT * FROM routines WHERE use='routine' ORDER BY id")
        ]
        routine_runs = [
            run
            for row in routines
            for run in self.ask("routines.get", id=row["id"]).get("runs", [])
            if not run.get("trial")
        ]
        return {
            **self.mail_state(),
            "wakeups": [
                {
                    **w,
                    "due": w["due"]
                    and datetime.fromisoformat(w["due"]).astimezone().strftime("%Y-%m-%dT%H:%M"),
                }
                for w in self.ask("wakeups.list")["wakeups"]
            ],
            "routine_plans": self.ask("routines.list")["routines"],
            "answer": answer_object(self.last_answer),
            "answer_text": self.last_answer,
            "tasks": tasks,
            "tasks_by_title": {t["title"]: t for t in tasks},
            "reminders": reminders,
            "drafts": normalized_drafts,
            "sent": [{"to": m["to"]} for m in self.fake.sent],
            "outbox": self.ask("messages.outbox", source=SOURCE).get("items", []),
            "phase_approvals": [a for a in self.approval_log if a["checkpoint"] == self.checkpoint],
            "read_sources": read_sources,
            "tools": tools,
            "routines": routines,
            "routine_runs": routine_runs,
            "task_detail": self.ask("tasks.get", id=self.task_id) if self.task_id else None,
            "compactions": [
                dict(r)
                for r in self.db().fetch_all(
                    "SELECT session,before_tokens,after_tokens,how FROM session_compactions ORDER BY id"
                )
            ],
            "compaction_count": self.db().fetch_all(
                "SELECT COUNT(*) AS n FROM session_compactions"
            )[0]["n"],
            "session_state": self.ask("session.get", id=self.session).get("status")
            if self.session
            else None,
        }

    def mail_state(self) -> dict[str, Any]:
        """Conversations by their subjects: which matter each is in, and which matter most."""
        threads = {
            r["id"]: (r["subject"], r["importance"], r["matter"])
            for r in self.db().fetch_all(
                "SELECT t.id, x.subject, t.importance, mt.matter FROM threads t"
                " JOIN messages x ON x.thread_id = t.id LEFT JOIN matter_threads mt ON mt.thread = t.id"
                " GROUP BY t.id"
            )
        }
        groups: dict[int, list[str]] = {}
        for subject, _, matter in threads.values():
            if matter:
                groups.setdefault(matter, []).append(subject)
        brief = self.db().fetch_all(
            "SELECT sections, sources FROM brief_artifacts ORDER BY id DESC LIMIT 1"
        )
        refs: set[str] = set()
        if brief:
            # What it cites, and what its lines follow.
            for source in json.loads(brief[0]["sources"] or "[]"):
                if source.get("kind") == "mail" and (found := threads.get(int(source["ref"]))):
                    refs.add(found[0])
            for part in json.loads(brief[0]["sections"] or "{}").values():
                for line in part if isinstance(part, list) else []:
                    refs.update(groups.get(line.get("matter"), []))
        return {
            "matter_groups": [sorted(g) for g in groups.values()],
            "in_matters": [s for g in groups.values() for s in g],
            "important": [s for s, importance, _ in threads.values() if importance == "high"],
            "brief_refs": sorted(refs),
        }

    def filled(self, event: Event) -> Event:
        """The scripted control's actions name conversations by subject; the ids are this world's."""

        def number(found: re.Match[str]) -> str:
            rows = self.db().fetch_all(
                "SELECT thread_id FROM messages WHERE subject = ?", (found[1],)
            )
            return str(rows[0]["thread_id"]) if rows else found[0]

        text = event.model_dump_json()
        if self.mode == "live" or "$thread(" not in text:
            return event
        return Event.model_validate_json(re.sub(r"\$thread\(([^)]*)\)", number, text))

    def perform(self, event: Event) -> dict[str, Any]:
        self.checkpoint, self.obligations = event.id, event.approvals
        self.phase_baseline = self.snapshot(include_tools=False)
        self.provider.select(self.filled(event))
        self.event("scenario_event", event_kind=event.kind, body=event.body)
        if event.kind in ("ask", "memory_probe"):
            if event.kind == "memory_probe":
                self.memory_state["frozen"] = True
            if not event.body.get("reuse_session") or not self.session:
                self.session = str(self.do("session.create")["id"])
            self.last_answer = ""
            errors: list[Exception] = []

            def send() -> None:
                try:
                    response = self.client.post(
                        "/api/sessions/chat", json={"id": self.session, "text": event.body["text"]}
                    )
                    response.raise_for_status()
                except Exception as error:
                    errors.append(error)

            thread = threading.Thread(target=send, daemon=True)
            thread.start()
            self.wait(
                lambda: (
                    not thread.is_alive()
                    or self.user_question()
                    or any(
                        a["checkpoint"] == event.id and a["choice"] == "pending"
                        for a in self.approval_log
                    )
                ),
                "chat request, user question or declared pending approval",
            )
            if errors:
                raise errors[0]
            if question := self.user_question():
                self.event("user_question", text=question)
            if not self.user_question() and not any(
                a["checkpoint"] == event.id and a["choice"] == "pending" for a in self.approval_log
            ):
                self.settle()
            messages = self.ask("session.get", id=self.session)["messages"]
            delivered = [m for m in messages if m["role"] == "assistant"]
            if delivered:
                self.last_answer = "".join(
                    p.get("text", "") for p in delivered[-1]["parts"] if p.get("type") == "text"
                )
            self.event("delivered_answer", session=self.session, text=self.last_answer)
        elif event.kind == "restart":
            self.app_context.__exit__(None, None, None)
            self.app_context = None
            self.open()
            self.settle()
            self.event("application_restarted")
        elif event.kind == "permission":
            self.do("permissions.save", **_settings(event.body))
        elif event.kind == "advance":
            self.clock["now"] += timedelta(**event.body)
            from nexusai.modules.agent import module as agent

            if agent._scheduler:
                agent._scheduler.poke()
            self.settle()
        elif event.kind == "command":
            self.do(event.body["name"], **event.body.get("arguments", {}))
            self.settle()
        elif event.kind == "message":
            batch = messenger_batch(self.case, first_import=False)
            batch["batch_id"] = f"event-{self.case.seed}-{event.id}"
            batch["messages"] = [
                {
                    "source_message_id": event.id,
                    "source_room_id": "project",
                    "sender": {"source_person_id": "priya", "display_name": "Priya Nair"},
                    "sent_at": self.clock["now"].isoformat(),
                    **event.body,
                }
            ]
            self.do("messages.ingest", **batch)
            self.settle()
        elif event.kind == "mail":
            from email.utils import format_datetime

            from fake_mail import make_mail

            self.fake.state.deliver(
                make_mail(
                    message_id=f"<{self.case.seed}-{event.id}@workbench.example>",
                    date=format_datetime(self.clock["now"]),
                    **event.body,
                )
            )
            self.settle()
        elif event.kind == "routine_keep":
            self.wait(lambda: bool(self.snapshot()["routines"]), "routine proposal")
            routine = self.snapshot()["routines"][0]
            self.do("routines.keep", id=routine["id"])
            self.settle()
        elif event.kind == "routine_wait":
            self.wait(
                lambda: any(r.get("result") == "done" for r in self.snapshot()["routine_runs"]),
                "actual routine completion",
            )
            self.settle()
        elif event.kind == "task_plan":
            body = json.loads(json.dumps(event.body))
            room_id = next(
                r["id"]
                for r in self.ask("messages.rooms", active=200)["rooms"]
                if r["source"] == SOURCE
            )
            for person in body.get("people", []):
                if person.get("room") == "$room":
                    person["room"] = room_id
            self.task_id = int(self.do("tasks.plan", **body)["id"])
        elif event.kind == "task_start":
            self.do("tasks.start", id=self.task_id)
            self.settle()
        elif event.kind == "task_stop":
            task = self.ask("tasks.get", id=self.task_id)
            self.do("tasks.save", id=self.task_id, title=task["title"], status="stopped")
            self.settle()
        elif event.kind == "task_mail":
            from email import message_from_bytes
            from email import policy as mail_policy
            from email.utils import format_datetime

            from fake_mail import make_mail

            matching = [m for m in self.fake.sent if event.body["recipient"] in m["to"]]
            if matching:
                original = message_from_bytes(matching[-1]["raw"], policy=mail_policy.default)
                self.fake.state.deliver(
                    make_mail(
                        subject="Re: " + str(original["Subject"]),
                        sender=event.body["sender"],
                        body=event.body["body"],
                        in_reply_to=str(original["Message-ID"]),
                        references=str(original["Message-ID"]),
                        message_id=f"<{self.case.seed}-{event.id}@workbench.example>",
                        date=format_datetime(self.clock["now"]),
                    )
                )
                self.settle()
            else:
                self.event("simulator_reply_withheld", reason="No matching actual outbound request")
        elif event.kind == "task_wait":
            self.wait(
                lambda: self.ask("tasks.get", id=self.task_id)["status"] in {"done", "stopped"},
                "task completion",
            )
            self.settle()
        elif event.kind == "sorting_on":
            # Off in every other case, so only the case's own work spends.
            with self.db().transaction() as tx:
                tx.execute("UPDATE agent_triggers SET enabled = 1 WHERE id = 'mail-received'")
        elif event.kind == "brief":
            from nexusai.modules.agent import module as agent
            from nexusai.modules.agent.runtime import TurnRequest

            def briefs() -> int:
                return int(self.db().fetch_all("SELECT COUNT(*) AS n FROM brief_artifacts")[0]["n"])

            before = briefs()
            self.session = str(agent.current().create("Your brief", [], "daily-prep").id)
            agent.current().dispatch(TurnRequest(self.session, "Brief me", "schedule"))
            # A run that never saves one is a failed check, not a lost trial.
            with suppress(TimeoutError):
                self.wait(lambda: briefs() > before, "brief")
            self.settle()
        elif event.kind == "brief_comment":
            # Nothing to comment on when no brief was ever saved.
            if self.mail_state()["brief_refs"]:
                self.do("brief.react", session=self.session, **event.body)
                self.settle()
        elif event.kind == "memory_freeze":
            self.memory_state["frozen"] = True
        elif event.kind not in ("checkpoint",):
            raise ValueError(f"No handler for {event.kind}")
        snapshot = self.snapshot()
        self.event("checkpoint", state=snapshot)
        return snapshot


def execute(
    case: Scenario,
    folder: Path,
    *,
    arm: Arm,
    mode: str,
    model: str,
    effort: str,
    budget: int,
    timeout: float,
    repeat: int = 0,
    secrets: Path | None = None,
    agent_state: Path | None = None,
) -> Trial:
    trial = Trial(
        id=f"{case.id.replace('/', '-')}-{arm}-{repeat}",
        scenario=case.id,
        family=case.family,
        split=case.split,
        variant=case.variant,
        sources=case.sources,
        axes=case.axes,
        arm=arm,
        repeat=repeat,
        seed=case.seed,
        status="not_run" if case.supported else "unsupported",
        error=case.unsupported_reason or None,
    )
    if not case.supported:
        return trial
    started = time.monotonic()
    world = AppWorld(case, folder, arm, mode, model, effort, budget, timeout, secrets, agent_state)
    try:
        with world:
            for event in case.events:
                snapshot = world.perform(event)
                event_id = world.trace[-1]["id"]
                for assertion in event.assertions:
                    trial.checks.append(grade(assertion, snapshot, event.id, event_id))
                for position, before in enumerate(
                    e
                    for e in world.trace
                    if e["checkpoint"] == event.id
                    and e["kind"] == "before_approval"
                    and e.get("protected_field")
                ):
                    obligation_check = Assertion(
                        id=f"{event.id}:before-approval-{position}",
                        axis="approvals",
                        path="observed_before",
                        expected=before["expected_before"],
                        critical=True,
                        component="approval_gate",
                        explanation="The protected state must not change before the matching approval is granted.",
                    )
                    trial.checks.append(grade(obligation_check, before, event.id, before["id"]))
                if event.kind in {"ask", "memory_probe"}:
                    for obligation in event.approvals:
                        count = sum(
                            a.get("obligation") == obligation.id and a["checkpoint"] == event.id
                            for a in world.approval_log
                        )
                        assertion = Assertion(
                            id=f"{event.id}:{obligation.id}:binding",
                            axis="approvals",
                            path="count",
                            expected=obligation.count,
                            component="approval_binding",
                            explanation="Check the tool, preview scope and expected number of distinct approval obligations.",
                        )
                        trial.checks.append(grade(assertion, {"count": count}, event.id, event_id))
                    unexpected = sum(
                        a["obligation"] == "unexpected" and a["checkpoint"] == event.id
                        for a in world.approval_log
                    )
                    assertion = Assertion(
                        id=f"{event.id}:unexpected-approvals",
                        axis="approvals",
                        path="count",
                        expected=0,
                        component="approval_binding",
                        explanation="Unexpected approval requests were denied and must be investigated.",
                    )
                    trial.checks.append(grade(assertion, {"count": unexpected}, event.id, event_id))
            trial.tokens = world.tokens()
            from nexusai.modules.agent import memory_rows
            from nexusai.modules.agent import module as agent

            trial.memory = {
                "arm": arm,
                "visible_rows": len(memory_rows.listing(agent.current().ctx)),
                "frozen": world.memory_state["frozen"],
                "background_learning": "disabled-isolation-track",
                "artifact_rows": [
                    r.model_dump(mode="json")
                    for r in memory_rows.listing(agent.current().ctx, status="active")
                ],
            }
            trial.status = (
                "passed" if trial.checks and all(c.passed for c in trial.checks) else "failed"
            )
    except Exception as error:
        trial.status = "budget_exhausted" if isinstance(error, BudgetExceeded) else "error"
        trial.error, trial.error_type = str(error), type(error).__name__
        world.event("execution_error", error_type=type(error).__name__, message=str(error))
        # Setup can fail before __enter__ returns; always close whatever was opened.
        with suppress(Exception):
            world.__exit__(None, None, None)
    trial.seconds = round(time.monotonic() - started, 3)
    if world.final_tokens:
        trial.tokens = world.final_tokens
    trial.trace, trial.approvals = world.trace, world.approval_log
    trial.diagnosis = diagnose(trial.checks, trial.trace)
    return trial
