"""An isolated corporate messenger demo, reading rooms from a separate Matrix service.

Run: uv run python tests/messenger_demo.py
Open the worktree frontend against http://127.0.0.1:4162.
Start tests/matrix_demo.py first. Posty uses the real configured model by default. Pass --scripted for deterministic walkthroughs.
The live demo uses the real database, room API, agent runtime and event stream.
"""

import argparse
import json
import os
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import uvicorn

from nexusai.api.app import MODULES, create_app
from nexusai.kernel.config import load_config
from nexusai.kernel.home import create_home
from nexusai.modules.agent import channel, gateway
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import ModelRequest, ReasoningChunk, TextChunk, ToolCall
from nexusai.modules.messages import matrix
from nexusai.modules.messages.matrix import Handoff, MatrixReader

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / ".test-instance" / "messenger-demo"


class DemoProvider:
    name = "messenger-demo-script"

    def __init__(self) -> None:
        self.jobs: dict[str, dict[str, Any]] = {}
        self.calls: dict[str, int] = {}
        self.shutdown = threading.Event()

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        session = (request.thread or "").split("/")[0]
        job = self.jobs.get(session)
        if not job:
            yield TextChunk(
                "This is the isolated messenger demo. Replies are scripted; no external services or real models are connected."
            )
            return
        call = self.calls.get(session, 0)
        self.calls[session] = call + 1
        if call == 0:
            yield ToolCall(uuid.uuid4().hex, "messages_recent", {"room": job["room"], "limit": 16})
            return
        if call == 1 and job["mode"] == "waiting":
            yield ToolCall(
                uuid.uuid4().hex,
                "ask_user",
                {
                    "question": "Demo: how would you like to handle Aditya’s pending interview feedback?",
                    "options": [
                        "Prepare a feedback outline",
                        "Remind me before Friday",
                        "I’ll handle it myself",
                    ],
                },
            )
            return
        if job["mode"] == "working":
            yield TextChunk(
                "**Scripted demo — reviewing this room.** I’m checking the escalation timeline and separating confirmed facts from missing information. Nothing will be sent to the customer."
            )
            # A genuine active turn, held by a deterministic provider for visual inspection.
            # The runtime's Stop control interrupts on the next chunk (at most one second).
            for second in range(900):
                if self.shutdown.wait(1):
                    return
                yield ReasoningChunk(
                    " Checking the demo timeline and open dependencies. "
                    if second % 12 == 0
                    else " "
                )
        yield TextChunk(job["answer"])


def seed(
    provider: DemoProvider | None,
    reader: MatrixReader | None = None,
    matrix_scenarios: dict[str, Any] | None = None,
) -> dict[str, Any]:
    runtime = agent.current()
    ctx = runtime.ctx
    endpoints = {name: endpoint for module in MODULES for name, endpoint in module.commands.items()}

    def command(name: str, body: dict[str, Any]) -> Any:
        endpoint = endpoints[name]
        return endpoint.handler(endpoint.input_model.model_validate(body), ctx)

    # Retire the previous walkthrough's private jobs, including orphaned source sessions.
    # Their history stays archived, but old questions must not inflate the demo's inbox.
    titles = ("sync-platform-team", "release-4.2", "hiring-sync-backend", "zentrix-escalation")
    for old in ctx.bus.db.fetch_all(
        "SELECT id FROM agent_sessions WHERE agent = 'session' AND title IN (?, ?, ?, ?)"
        " AND EXISTS (SELECT 1 FROM model_calls c WHERE c.session = agent_sessions.id"
        " AND c.provider = 'messenger-demo-script')",
        titles,
    ):
        runtime.stop(old["id"])
        for ask in ctx.bus.db.fetch_all(
            "SELECT id FROM channel_messages WHERE session = ? AND status = 'open'",
            (old["id"],),
        ):
            channel.close(ctx, ask["id"], "dismissed", None)
        runtime.mark_seen(old["id"])
        runtime._set(old["id"], archived=1)
        with ctx.bus.db.transaction() as tx:
            tx.execute("DELETE FROM agent_room_sessions WHERE session = ?", (old["id"],))

    # Corporate history is read exclusively through Matrix HTTP endpoints.
    handoff_path = Path(
        os.environ.get("NEXUSAI_MATRIX_HANDOFF", ROOT / ".test-instance/matrix-demo/handoff.json")
    )
    owned_reader = False
    if reader is None:
        reader = matrix.active_reader()
        if reader is None:
            reader = MatrixReader(ctx, Handoff.read(handoff_path))
            owned_reader = True
    reader.sync_once()
    scenarios = matrix_scenarios or json.loads((handoff_path.parent / "scenarios.json").read_text())
    owner = reader.config.person_user_id
    source_id = reader.source
    own_person = ctx.bus.db.fetch_all(
        "SELECT display_name FROM chat_people WHERE source = ? AND source_person_id = ?",
        (source_id, owner),
    )
    display_name = own_person[0]["display_name"] if own_person else owner
    command("onboarding.finish", {})
    command(
        "profile.update",
        {
            "name": display_name,
            "about": (
                "Corporate Matrix demonstration; Posty replies are scripted."
                if provider
                else "Corporate Matrix workspace with live ChatGPT assistance."
            ),
        },
    )
    command("me.save", {"names": [display_name], "ids": [owner], "addresses": [], "not_you": []})
    # Remove the preceding direct-ingest demo, without touching any production source.
    for old_source in ("demo-developer", "demo-manager"):
        command("messages.sources.forget", {"source": old_source})
    rows = ctx.bus.db.fetch_all(
        "SELECT id, source_room_id FROM chat_rooms WHERE source = ?", (source_id,)
    )
    by_matrix_id = {row["source_room_id"]: row["id"] for row in rows}
    mapped = {key: by_matrix_id[value] for key, value in scenarios["rooms"].items()}
    total = int(
        ctx.bus.db.fetch_all("SELECT COUNT(*) FROM chat_messages WHERE source = ?", (source_id,))[
            0
        ][0]
    )
    if owned_reader:
        reader.http.close()

    cases = [
        (
            "manager/team",
            "done",
            "Give me a concise action list for this week, including what needs my approval.",
            "**Scripted demo — your priorities**\n\n- Review IAM-5521 for Arun’s production read access.\n- Escalate the DBA review for Jin’s SYNC-1201.\n- Confirm cover for Neha’s Dec 23–Jan 2 leave.\n- Follow up on the three sync-resume regression failures.\n\nI’ve prepared this privately; no approvals or messages were sent.",
        ),
        (
            "developer/release-42",
            "done",
            "Review release 4.2. Tell me the blockers, their owners and the next decision. Keep the findings here.",
            "**Scripted demo — release 4.2 review**\n\n- **SYNC-1201 — Jin:** blocking release; DBA review is still a dependency.\n- **SYNC-1187 — QA:** three sync-resume regression failures; the regression pass is 92% complete.\n- **Next decision:** go/no-go on Thursday at 4 pm.\n\nSuggested next step: ask Jin for the DBA ETA and Priyanka for the retest result before the meeting. This is a private draft; nothing was sent to the source messenger.",
        ),
        (
            "manager/hiring",
            "waiting",
            "Help me prepare my pending feedback for Aditya. Ask me before deciding what to do.",
            "**Scripted demo:** I recorded your choice for this walkthrough. No candidate decision or message was sent.",
        ),
        (
            "manager/zentrix",
            "working",
            "Investigate the Zentrix escalation. Read the room, identify dependencies and prepare a private update for me.",
            "**Scripted demo:** escalation review is complete. No customer communication was sent.",
        ),
    ]
    sessions: dict[str, str] = {}
    for key, mode, prompt, answer in cases if provider else []:
        room = mapped[key]
        command(
            "messages.room.set",
            {
                "id": room,
                "pinned": True,
                "posty": {"messaged": "off", "tagged": "off", "posty": "auto"},
            },
        )
        session = command("messages.roomSession", {"id": room}).session
        sessions[key] = session
        assert provider is not None
        provider.jobs[session] = {"room": room, "mode": mode, "answer": answer}
        runtime.send(session, prompt)
        if mode == "done":
            deadline = time.monotonic() + 15
            while runtime.active_turn(session) is not None and time.monotonic() < deadline:
                time.sleep(0.05)
    return {
        "demo": True,
        "scripted": provider is not None,
        "rooms": mapped,
        "sessions": sessions,
        "message_count": total,
        "matrix_source": source_id,
        "matrix_user_id": owner,
        "matrix_homeserver": reader.config.homeserver_url,
        "matrix_database": scenarios["database"],
        "database": str(DEMO / "home/system/nexusai.db"),
    }


def build_app(*, scripted: bool = False) -> Any:
    DEMO.mkdir(parents=True, exist_ok=True)
    os.environ["NEXUSAI_APP_DATA"] = str(DEMO / "app-data")
    os.environ["NEXUSAI_ENV_FILE"] = str(DEMO / "no.env")
    if scripted:
        os.environ["NEXUSAI_MODEL_HUB"] = "http://127.0.0.1:9"
    os.environ.setdefault(
        "NEXUSAI_MATRIX_HANDOFF", str(ROOT / ".test-instance/matrix-demo/handoff.json")
    )
    if not Path(os.environ["NEXUSAI_MATRIX_HANDOFF"]).exists():
        raise SystemExit("Start tests/matrix_demo.py first; its Matrix handoff.json is required.")
    config = load_config(DEMO / "home")
    config = replace(
        config,
        secrets_test_file=DEMO / "secrets.json",
        require_install_token=False,
        agent=replace(config.agent, learn_emails=0),
    )
    create_home(config.home)
    provider = DemoProvider() if scripted else None
    if provider:
        gateway.resolve_provider = lambda _: (provider, "messenger-demo-script")
    app = create_app(config)
    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application: Any) -> Any:
        async with original(application):
            application.state.messenger_demo = seed(provider)
            (DEMO / "scenarios.json").write_text(
                json.dumps(application.state.messenger_demo, indent=2)
            )
            print(
                f"MESSENGER DEMO READY: {len(application.state.messenger_demo['rooms'])} rooms, {application.state.messenger_demo['message_count']} messages",
                flush=True,
            )
            try:
                yield
            finally:
                if provider:
                    provider.shutdown.set()

    app.router.lifespan_context = lifespan

    @app.get("/api/demo/scenarios")
    def scenarios() -> Any:
        data = app.state.messenger_demo
        count = agent.current().db.fetch_all(
            "SELECT COUNT(*) FROM chat_messages WHERE source = ?", (data["matrix_source"],)
        )[0][0]
        return {**data, "message_count": count}

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=4162)
    parser.add_argument(
        "--scripted", action="store_true", help="Use fake model replies for UI walkthroughs"
    )
    args = parser.parse_args()
    uvicorn.run(
        build_app(scripted=args.scripted),
        host="127.0.0.1",
        port=args.port,
        timeout_graceful_shutdown=3,
    )
