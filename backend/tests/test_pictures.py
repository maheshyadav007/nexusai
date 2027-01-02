# ruff: noqa: F811
"""Pictures reach a model that sees them (docs/IMAGES_PLAN.md): attached in chat, and the
browser's screenshots. Google and the browser server are faked."""

import base64
import json
import os
import sys
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp import StdioServerParameters
from PIL import Image

from nexusai.kernel.config import Config
from nexusai.modules.agent import cli_runs, gemini_api, pictures
from nexusai.modules.agent.claude_cli import ClaudeCliProvider
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import (
    Message,
    ModelRequest,
    Picture,
    TextChunk,
    ToolCall,
    _responses_input,
)
from nexusai.modules.connectors import local
from test_agent_work import Script, wait
from test_builtin_integrations import FAKE, add
from test_chat_engine import chat, new_session, status
from test_gemini_api import (  # noqa: F401
    FakeGoogle,
    app_config,
    client,
    effort,
    fake,
    google,
    models,
    project,
    script,
    sign_in,
    user_agent,
    work_config,
)

SHOT = "mcp_browser_browser_take_screenshot"


def picture(form: str = "PNG", size: tuple[int, int] = (60, 40), **saved: Any) -> bytes:
    out = BytesIO()
    Image.new("RGB", size, "blue").save(out, form, **saved)
    return out.getvalue()


def attach(client: TestClient, session: str, name: str, data: bytes) -> str:
    key: str = client.post("/api/documents/upload", params={"name": name}, content=data).json()[
        "key"
    ]
    client.post(
        "/api/commands/session.setContext", json={"id": session, "context": [f"document:{key}"]}
    )
    return key


def opened(data: str) -> Image.Image:
    return Image.open(BytesIO(base64.b64decode(data)))


@pytest.fixture
def seeing(script: Script) -> Script:
    script.sees = True  # type: ignore[attr-defined]
    return script


def test_an_attached_picture_reaches_gemini_before_the_words(
    client: TestClient, google: FakeGoogle
) -> None:
    sign_in(client)
    session = new_session(client)
    client.post("/api/commands/session.setModel", json={"id": session, "model": "gemini"})
    exif = Image.Exif()
    exif[0x010E] = "taken-at-home"
    data = picture("JPEG", (3000, 1000), exif=exif)
    attach(client, session, "whiteboard.jpg", data)
    chat(client, session, "What does it say?")

    parts = google.calls("streamGenerateContent")[-1]["request"]["contents"][0]["parts"]
    assert list(parts[0]) == ["inlineData"] and parts[0]["inlineData"]["mimeType"] == "image/jpeg"
    sent = parts[0]["inlineData"]["data"]
    assert opened(sent).size == (2048, 683)
    assert b"taken-at-home" in data and b"taken-at-home" not in base64.b64decode(sent)
    assert "whiteboard.jpg" in parts[1]["text"] and "What does it say?" in parts[1]["text"]

    # The record says a picture went. Neither it nor the saved chat holds the picture.
    record = current().db.fetch_all("SELECT layers FROM model_calls ORDER BY id DESC LIMIT 1")
    assert "[picture] image/jpeg" in record[0]["layers"]
    home = current().ctx.config.home
    for path in home.rglob("*"):
        if path.is_file():
            assert sent[:200].encode() not in path.read_bytes(), path


def test_the_next_message_and_trying_again_still_have_it(
    client: TestClient, seeing: Script
) -> None:
    session = new_session(client)
    attach(client, session, "chart.png", picture())
    seeing.default = [TextChunk("ok")]
    chat(client, session, "Describe it")
    first = seeing.requests[-1].messages[0].pictures
    assert len(first) == 1
    chat(client, session, "And the colour?")
    assert [len(m.pictures) for m in seeing.requests[-1].messages if m.role == "user"] == [1, 0]

    session = new_session(client)
    key = attach(client, session, "chart.png", picture())
    chat(client, session, "Describe it")
    saved = "SELECT pictures FROM agent_turns WHERE session = ?"
    assert json.loads(current().db.fetch_all(saved, (session,))[0]["pictures"]) == [key]
    before = len(seeing.requests)
    chat(client, session, "Describe it", retry=True)
    assert len(seeing.requests) == before + 1
    assert len(seeing.requests[-1].messages) == 1 and seeing.requests[-1].messages[0].pictures


def test_only_the_newest_three_are_sent(client: TestClient, seeing: Script) -> None:
    session = new_session(client)
    seeing.default = [TextChunk("ok")]
    keys = []
    for n in range(4):
        keys.append(attach(client, session, f"p{n}.png", picture(size=(50 + n, 40))))
        chat(client, session, f"Picture {n}")
    asked = [m for m in seeing.requests[-1].messages if m.role == "user"]
    assert [len(m.pictures) for m in asked] == [0, 1, 1, 1]
    assert pictures.OLDER.format(key=keys[0]) in asked[0].text


def test_a_model_that_cant_see_and_a_broken_picture_are_said_in_words(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    script.default = [TextChunk("ok")]
    key = attach(client, session, "chart.png", picture())
    chat(client, session, "Describe it")
    asked = script.requests[-1].messages[0]
    assert not asked.pictures and pictures.CANT_SEE.format(key=key) in asked.text

    script.sees = True  # type: ignore[attr-defined]
    key = attach(client, session, "broken.png", b"not a picture")
    chat(client, session, "And this?")
    asked = script.requests[-1].messages[-1]
    assert not asked.pictures and pictures.UNREADABLE.format(key=key) in asked.text


def test_a_transparent_or_huge_picture_is_made_sendable() -> None:
    out = BytesIO()
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(out, "PNG")
    assert opened(pictures.prepared(out.getvalue()).data).getpixel((0, 0)) == (255, 255, 255)
    noise = BytesIO()
    Image.effect_noise((2048, 2048), 100).convert("RGB").save(noise, "PNG")
    made = pictures.prepared(noise.getvalue())
    assert made.mime == "image/jpeg" and made.size <= pictures.LARGEST


def test_a_tools_picture_goes_inside_its_answer_from_gemini_3_and_beside_it_before() -> None:
    said = [
        Message("assistant", tool_calls=[ToolCall("a", "look", {})]),
        Message("tool", "Here", tool_call_id="a", pictures=[Picture("image/png", "AAAA")]),
    ]
    shown = {"inlineData": {"mimeType": "image/png", "data": "AAAA"}}
    newer = gemini_api._contents(said, "gemini-3.8-flash")[1]["parts"]
    assert len(newer) == 1 and newer[0]["functionResponse"]["parts"] == [shown]
    older = gemini_api._contents(said, "gemini-2.5-pro")[1]["parts"]
    assert "parts" not in older[0]["functionResponse"] and older[1] == shown


def test_chatgpt_and_claude_are_sent_pictures_before_their_words(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shot = Picture("image/png", "AAAA")
    said = [
        Message("user", "Look", pictures=[shot]),
        Message("assistant", tool_calls=[ToolCall("a", "look", {})]),
        Message("tool", "Here", tool_call_id="a", pictures=[shot]),
    ]
    seen = {"type": "input_image", "image_url": "data:image/png;base64,AAAA"}
    asked, _, answered = _responses_input(said)
    assert asked["content"] == [seen, {"type": "input_text", "text": "Look"}]
    assert answered["output"] == [seen, {"type": "input_text", "text": "Here"}]

    record = tmp_path / "claude.json"
    fake = Path(__file__).with_name("fake_claude.py")
    monkeypatch.setenv("NEXUSAI_CLAUDE_CLI", f"{sys.executable} {fake}")
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(record))
    ctx = current().ctx
    first = ModelRequest("claude-cli", "Be brief.", said[:1], thread="t")
    list(ClaudeCliProvider(ctx).stream(first))
    call = json.loads(record.read_text())
    assert call["args"][-2:] == ["--input-format", "stream-json"]
    blocks = json.loads(call["prompt"])["message"]["content"]
    assert [b["type"] for b in blocks] == ["image", "text", "text"]
    assert blocks[0]["source"] == {"type": "base64", "media_type": "image/png", "data": "AAAA"}
    # Claude Code keeps the picture in its session, so the next message goes as plain text.
    more = [*said[:1], Message("assistant", "Hello from Claude."), Message("user", "And?")]
    list(ClaudeCliProvider(ctx).stream(ModelRequest("claude-cli", "Be brief.", more, thread="t")))
    call = json.loads(record.read_text())
    assert "--resume" in call["args"] and call["prompt"] == cli_runs.as_text(
        [{"role": "user", "content": "And?"}]
    )


# The browser


@pytest.fixture
def browser(client: TestClient, app_config: Config, monkeypatch: pytest.MonkeyPatch) -> Any:
    folder = app_config.home / "scratch" / "browser"

    def start(identifier: str, home: Path, fields: Any = None) -> StdioServerParameters:
        env = {**os.environ, "FAKE_SCREENSHOTS": str(folder)}
        return StdioServerParameters(command=sys.executable, args=[str(FAKE)], env=env)

    monkeypatch.setattr(local, "command", start)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "page-old.png").write_bytes(b"kept")
    os.utime(folder / "page-old.png", (1, 1))
    add(client)
    yield folder
    local.servers.stop_all()


def look(client: TestClient, script: Script, *calls: dict[str, Any]) -> Any:
    session = new_session(client)
    script.replies = [
        *([ToolCall(f"shot-{n}", SHOT, given)] for n, given in enumerate(calls)),
        [TextChunk("Done.")],
    ]
    chat(client, session, "Look at the page")
    wait(lambda: status(client, session) == "done", "the run")
    return [m for m in script.requests[-1].messages if m.role == "tool"]


def test_only_the_newest_screenshot_is_sent_and_no_copy_stays(
    client: TestClient, seeing: Script, browser: Path
) -> None:
    first, second = look(client, seeing, {}, {"filename": ""})
    assert not first.pictures and len(second.pictures) == 1
    assert opened(second.pictures[0].data).size == (42, 30)
    # Files that were there before stay.
    assert [path.name for path in browser.iterdir()] == ["page-old.png"]


def test_a_screenshot_saved_for_the_person_is_kept(
    client: TestClient, seeing: Script, browser: Path
) -> None:
    (saved,) = look(client, seeing, {"filename": "receipt.png"})
    assert not saved.pictures and "receipt.png" in saved.text
    assert (browser / "receipt.png").exists()


def test_a_model_that_cant_see_gets_no_screenshot(
    client: TestClient, script: Script, browser: Path
) -> None:
    (shot,) = look(client, script, {})
    assert not shot.pictures and pictures.CANT_SEE_SCREEN in shot.text


def test_making_pictures_is_offered_only_with_the_chatgpt_sign_in(client: TestClient) -> None:
    """Without it the tool isn't in the list, so nothing changes for those people."""

    def listed() -> set[str]:
        return {t["name"] for t in client.post("/api/queries/tools.catalog").json()["tools"]}

    assert "make_picture" not in listed()
