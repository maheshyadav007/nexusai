"""Search by meaning: the model arrives safely, everything gets indexed, and words still work."""
# ruff: noqa: F811

import hashlib
import threading
from collections.abc import Iterator, Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.kernel.config import Config
from nexusai.modules.agent import signals
from nexusai.modules.agent.providers import TextChunk, ToolCall
from nexusai.modules.documents import module as documents
from nexusai.modules.mail import extract
from nexusai.modules.mail.extract import extract_detail, extract_safely
from nexusai.modules.semantic import downloader
from nexusai.modules.semantic import module as semantic
from nexusai.modules.semantic.catalog import DIMENSIONS, CatalogModel, ModelFile, folder
from nexusai.modules.semantic.downloader import download as real_download
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    connect,
    fake,  # noqa: F401
    script,  # noqa: F401
    thread_named,
    triaged,
    wait,
)
from test_chat_engine_tools import use_tool

# The fake model knows these are about the same thing, as a real one would.
TOPICS = [
    {"budget", "spending", "finance", "예산"},
    {"holiday", "vacation", "leave", "휴가"},
    {"outage", "downtime"},
]


class FakeEmbedder:
    def embed(self, texts: Sequence[str], *, query: bool) -> list[Any]:
        vectors = []
        for text in texts:
            words = set(text.lower().split())
            vector = np.zeros(DIMENSIONS, dtype=np.float32)
            for dimension, topic in enumerate(TOPICS):
                if words & topic:
                    vector[dimension] = 1.0
            if not vector.any():
                vector[DIMENSIONS - 1] = 1.0
            vectors.append(vector / np.linalg.norm(vector))
        return vectors


@pytest.fixture
def model_here(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(downloader, "is_complete", lambda *_: True)
    monkeypatch.setattr(semantic, "make_embedder", lambda *_: FakeEmbedder())


def status(client: TestClient) -> dict[str, Any]:
    result: dict[str, Any] = client.post("/api/queries/semantic.status").json()
    return result


def search(client: TestClient, text: str) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = client.post(
        "/api/queries/search.run", json={"query": text}
    ).json()["hits"]
    return hits


def all_indexed(client: TestClient) -> bool:
    now = status(client)
    return bool(now["total"]) and now["indexed"] >= now["total"]


def upload(client: TestClient, name: str, data: bytes) -> dict[str, Any]:
    response = client.post("/api/documents/upload", params={"name": name}, content=data)
    assert response.status_code == 200, response.text
    return response.json()


def document(client: TestClient, key: str) -> dict[str, Any]:
    found: dict[str, Any] = client.post("/api/queries/documents.get", json={"key": key}).json()
    return found["document"]


def read(client: TestClient, key: str) -> dict[str, Any]:
    wait(lambda: document(client, key)["status"] != "pending", "the file to be read")
    return document(client, key)


# Search


def test_mail_is_found_by_meaning_and_words_rank_with_it(
    client: TestClient, fake: FakeMail, model_here: None
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="cut the spending"))
    fake.state.deliver(make_mail(subject="Team lunch", body="biryani tuesday"))
    wait(lambda: all_indexed(client) and status(client)["total"] == 2, "indexing")

    # Nothing shares a word with this, so only meaning can find it.
    hits = search(client, "budget")
    assert [h["thread"]["subject"] for h in hits] == ["Finance review"]
    assert hits[0]["matched_by"] == "meaning"

    both = search(client, "spending")
    assert both[0]["thread"]["subject"] == "Finance review"
    assert both[0]["matched_by"] == "both"


def test_mail_waits_for_sorting_before_it_is_embedded(
    client: TestClient, fake: FakeMail, model_here: None
) -> None:
    """What the person keeps from the AI is sorted out first, so it's never embedded at all."""
    fake.state.deliver(make_mail(subject="Finance review", body="cut the spending"))
    connect(client, fake, sorted_first=False)
    wait(lambda: client.post("/api/queries/mail.status").json()["messages"] == 1, "the mail")
    wait(lambda: status(client)["ready"], "the model")
    assert status(client)["indexed"] == 0
    assert client.post("/api/commands/mail.sort.skip", json={}).status_code == 200
    wait(lambda: all_indexed(client) and status(client)["indexed"] == 1, "indexing after sorting")


def test_a_question_in_another_language_finds_it(
    client: TestClient, fake: FakeMail, model_here: None
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="the budget"))
    wait(lambda: all_indexed(client), "indexing")
    assert [h["thread"]["subject"] for h in search(client, "예산")] == ["Finance review"]


def test_filters_still_apply_to_what_meaning_found(
    client: TestClient, fake: FakeMail, model_here: None
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", sender="priya@x.com", body="budget"))
    wait(lambda: all_indexed(client), "indexing")
    found = client.post(
        "/api/queries/search.run", json={"query": "spending", "sender": "sam@x.com"}
    ).json()
    assert found["hits"] == []


def test_without_the_model_words_still_work_and_nothing_downloads_by_itself(
    client: TestClient, fake: FakeMail, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[bool] = []
    monkeypatch.setattr(downloader, "download", lambda *_: asked.append(True))
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="the budget"))
    thread_named(client, "Finance review")
    assert search(client, "budget")[0]["thread"]["subject"] == "Finance review"
    client.post("/api/queries/documents.list", json={"query": "budget"})
    client.post("/api/commands/semantic.setActive", json={"id": "all-minilm-l6-v2"})
    assert asked == []
    now = status(client)
    assert not now["ready"]
    assert {index["state"] for index in now["indexes"]} == {"off"}


def test_jobs_show_the_model_while_it_downloads(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()
    monkeypatch.setattr(downloader, "download", lambda *_: release.wait(10))
    client.post("/api/commands/semantic.download", json={})
    jobs = client.post("/api/queries/jobs.list").json()["jobs"]
    assert any(j["kind"] == "model" for j in jobs)
    release.set()


def test_the_agent_tool_finds_by_meaning(
    client: TestClient, script: Script, fake: FakeMail, model_here: None
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="cut the spending"))
    triaged(client, "Finance review")
    wait(lambda: all_indexed(client), "indexing")
    result = use_tool(
        client,
        script,
        ToolCall("t1", "search_mail", {"query": "budget", "by": "meaning"}),
    )
    assert "Finance review" in result


def test_when_skipped_the_agent_isnt_offered_it_and_is_told(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    script.replies = [[TextChunk("ok")]]
    with client.stream("POST", "/api/sessions/chat", json={"id": session, "text": "Hi"}) as reply:
        list(reply.iter_lines())
    request = script.requests[-1]
    assert "semantic_search" not in {tool.name for tool in request.tools}
    assert "Search by meaning is off" in request.instructions


def test_when_the_model_goes_midway_the_agent_hears_why(
    client: TestClient, script: Script, fake: FakeMail, model_here: None
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="the budget"))
    triaged(client, "Finance review")
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    script.gate = threading.Event()
    script.replies = [
        [ToolCall("t1", "search_mail", {"query": "budget", "by": "meaning"})],
        [TextChunk("Done.")],
    ]
    before = len(script.requests)

    def run() -> None:
        with client.stream(
            "POST", "/api/sessions/chat", json={"id": session, "text": "Go"}
        ) as reply:
            list(reply.iter_lines())

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    wait(lambda: len(script.requests) > before, "the first call")
    current = semantic.engine()
    assert current is not None
    current.is_ready = lambda: False  # type: ignore[method-assign]
    script.gate.set()
    worker.join(timeout=15)
    result = next(m.text for m in script.requests[-1].messages if m.role == "tool")
    assert "isn't available yet" in result and "Finance review" in result


def test_partial_results_say_how_much_they_cover(
    client: TestClient, script: Script, fake: FakeMail, model_here: None
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="cut the spending"))
    triaged(client, "Finance review")
    wait(lambda: all_indexed(client), "indexing")
    current = semantic.engine()
    assert current is not None
    # As if one email had just arrived and isn't ready yet.
    current._total = lambda kind: 2 if kind == "mail" else 0  # type: ignore[method-assign]
    result = use_tool(
        client, script, ToolCall("t1", "search_mail", {"query": "budget", "by": "meaning"})
    )
    assert "covers 1 of 2 emails" in result and "Finance review" in result


def test_the_old_search_by_meaning_name_points_at_search_mail(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """TOOLS_PLAN §2: search by meaning is a way of searching; the old name says where it went."""
    connect(client, fake)
    result = use_tool(client, script, ToolCall("t1", "semantic_search", {"query": "budget"}))
    assert "search_mail" in result


# Separate indexes and versions


def index(client: TestClient, kind: str) -> dict[str, Any]:
    return next(row for row in status(client)["indexes"] if row["kind"] == kind)


def test_mail_and_documents_keep_separate_files_outside_the_main_database(
    client: TestClient, fake: FakeMail, model_here: None, app_config: Config
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="the spending"))
    upload(client, "notes.txt", b"the budget for next year")
    wait(lambda: all_indexed(client) and status(client)["total"] == 2, "indexing")
    folder = app_config.home / "system" / "index"
    assert {path.name for path in folder.glob("*.db")} == {"mail.db", "document.db", "memory.db"}
    assert index(client, "mail")["indexed"] == 1
    assert index(client, "document")["indexed"] == 1
    bus = client.app.state.bus  # type: ignore[attr-defined]
    assert not bus.db.fetch_all(
        "SELECT 1 FROM sqlite_master WHERE name IN ('semantic_chunks', 'semantic_done')"
    )


def test_an_index_records_what_built_it(
    client: TestClient, fake: FakeMail, model_here: None
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="the spending"))
    wait(lambda: index(client, "mail")["indexed"] == 1, "indexing")
    mail = index(client, "mail")
    assert mail["state"] == "current"
    assert mail["built"]
    settings = mail["build_settings"]
    assert settings["model"] == "multilingual-e5-small"
    assert settings["revision"] and settings["files"]["model.onnx"]
    assert settings["chunk_chars"] and settings["most_chunks"] and settings["quantization"]
    assert "extractor" not in settings
    assert "extractor" in index(client, "document")["build_settings"]


def test_changed_settings_show_as_out_of_date_and_only_rebuild_when_asked(
    client: TestClient, fake: FakeMail, model_here: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="the spending"))
    upload(client, "notes.txt", b"the budget for next year")
    wait(lambda: all_indexed(client) and status(client)["total"] == 2, "indexing")
    before = index(client, "mail")["fingerprint"]
    monkeypatch.setattr(semantic, "CHUNK_CHARS", 500)
    mail = index(client, "mail")
    assert mail["fingerprint"] != before
    assert (mail["state"], mail["stale"]) == ("out_of_date", 1)
    # What's there keeps working until then.
    assert search(client, "budget")[0]["thread"]["subject"] == "Finance review"
    # Documents renew themselves, so only mail waits to be asked.
    assert index(client, "document")["state"] != "out_of_date"
    client.post("/api/commands/semantic.rebuild", json={"kind": "mail"})
    wait(lambda: index(client, "mail")["state"] == "current", "the rebuild")
    assert index(client, "document")["indexed"] == 1


def older(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """The file reader gets better, as an update to the app would bring."""
    monkeypatch.setattr(documents, "EXTRACTOR_VERSION", extract.EXTRACTOR_VERSION + 1)
    monkeypatch.setattr(semantic, "EXTRACTOR_VERSION", extract.EXTRACTOR_VERSION + 1)


def reader_versions(client: TestClient) -> set[int]:
    bus = client.app.state.bus  # type: ignore[attr-defined]
    return {
        row[0]
        for row in bus.db.fetch_all(
            "SELECT reader_version FROM documents UNION ALL SELECT reader_version FROM home_files"
            " UNION ALL SELECT reader_version FROM message_parts WHERE text IS NOT NULL"
        )
    }


def find_documents(client: TestClient, text: str) -> list[str]:
    found = client.post("/api/queries/documents.list", json={"query": text}).json()
    return [row["name"] for row in found["documents"]]


def test_a_better_file_reader_reads_older_documents_again_and_search_never_stops(
    client: TestClient,
    fake: FakeMail,
    model_here: None,
    app_config: Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connect(client, fake)
    fake.state.deliver(
        make_mail(
            subject="Figures",
            body="see file",
            attachments=[("sums.txt", "text/plain", b"the budget")],
        )
    )
    triaged(client, "Figures")
    artifact = app_config.home / documents.INDEXED_FOLDER / "note.txt"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(b"the budget")
    upload(client, "plan.txt", b"the budget")
    names = {"sums.txt", "note.txt", "plan.txt"}
    wait(lambda: index(client, "document")["indexed"] == 3, "indexing")
    assert set(find_documents(client, "spending")) == names

    # Held before anything new is embedded, to look at the time in between.
    go_on = threading.Event()
    embed = FakeEmbedder.embed

    def held(self: FakeEmbedder, texts: Sequence[str], *, query: bool) -> list[Any]:
        assert query or go_on.wait(20)
        return embed(self, texts, query=query)

    monkeypatch.setattr(FakeEmbedder, "embed", held)
    monkeypatch.setattr(
        documents, "extract_safely", lambda *_: extract.Extraction("the holiday", "ready")
    )
    older(client, monkeypatch)
    documents._reader_wake.set()
    wait(lambda: reader_versions(client) == {extract.EXTRACTOR_VERSION + 1}, "reading again")
    now = index(client, "document")
    assert (now["state"], now["indexed"], now["stale"]) == ("partial", 3, 3)
    assert set(find_documents(client, "spending")) == names
    health = client.post("/api/queries/cockpit.view").json()["health"]
    item = next(row for row in health if row["id"] == "index-document")
    assert (item["state"], item["detail"]) == ("working", "0 of 3 ready")
    assert item["link"] == "/settings?section=local-models"

    go_on.set()
    wait(lambda: index(client, "document")["state"] == "current", "the renewal")
    assert set(find_documents(client, "vacation")) == names
    assert find_documents(client, "spending") == []


def test_a_document_that_cant_be_read_again_keeps_its_older_text(
    client: TestClient, model_here: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("first.txt", "second.txt"):
        read(client, upload(client, name, f"the budget {name}".encode())["key"])
    wait(lambda: index(client, "document")["indexed"] == 2, "indexing")

    def broken(name: str, data: bytes) -> extract.Extraction:
        if name == "first.txt":
            raise RuntimeError("bad file")
        return extract.Extraction("", "failed", "No")

    monkeypatch.setattr(documents, "extract_safely", broken)
    older(client, monkeypatch)
    documents._reader_wake.set()
    wait(lambda: index(client, "document")["state"] == "current", "the renewal")
    assert set(find_documents(client, "budget")) == {"first.txt", "second.txt"}


def test_rebuilding_documents_keeps_them_searchable_meanwhile(
    client: TestClient, model_here: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    read(client, upload(client, "plan.txt", b"the budget")["key"])
    wait(lambda: index(client, "document")["indexed"] == 1, "indexing")
    go_on = threading.Event()
    embed = FakeEmbedder.embed

    def held(self: FakeEmbedder, texts: Sequence[str], *, query: bool) -> list[Any]:
        assert query or go_on.wait(20)
        return embed(self, texts, query=query)

    monkeypatch.setattr(FakeEmbedder, "embed", held)
    client.post("/api/commands/semantic.rebuild", json={"kind": "document"})
    assert index(client, "document")["stale"] == 1
    assert find_documents(client, "spending") == ["plan.txt"]
    go_on.set()
    wait(lambda: index(client, "document")["state"] == "current", "the rebuild")
    current = semantic.engine()
    assert current is not None
    assert len(current.stores["document"].db.fetch_all("SELECT 1 FROM chunks")) == 1


def test_a_document_match_says_which_page_it_was_on(
    client: TestClient, fake: FakeMail, model_here: None
) -> None:
    pad = "Nothing much here. " * 60
    body = f"[Page 1]\n{pad}\n\n[Page 2]\nThe budget is approved.".encode()
    upload(client, "report.txt", body)
    wait(lambda: index(client, "document")["indexed"] == 1, "indexing")
    found = client.post("/api/queries/documents.list", json={"query": "spending"}).json()
    assert [row["place"] for row in found["documents"]] == ["Page 2"]


def test_detection_finds_what_is_here_and_suits_the_computer(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(semantic, "_hub_answers", lambda *_: False)
    found = client.post("/api/queries/semantic.detect").json()
    assert found["on_this_computer"] == []
    assert found["reachable"] is False
    assert found["memory_bytes"] > 0 and found["free_bytes"] > 0

    class Small:
        total = 4 * 1024**3

    monkeypatch.setattr(semantic.psutil, "virtual_memory", lambda: Small)
    small = client.post("/api/queries/semantic.detect").json()
    assert (small["recommended"], small["reason"]) == ("all-minilm-l6-v2", "small_computer")
    monkeypatch.setattr(downloader, "is_complete", lambda *_: True)
    here = client.post("/api/queries/semantic.detect").json()
    assert here["reason"] == "already_here" and here["on_this_computer"]


def test_mail_search_tool_uses_meaning_too(
    client: TestClient, script: Script, fake: FakeMail, model_here: None
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="cut the spending"))
    triaged(client, "Finance review")
    wait(lambda: all_indexed(client), "indexing")
    script.replies = [[ToolCall("t1", "search_mail", {"query": "budget"})], [TextChunk("Done.")]]
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    with client.stream("POST", "/api/sessions/chat", json={"id": session, "text": "Go"}) as reply:
        list(reply.iter_lines())
    assert "Finance review" in script.requests[-1].messages[-1].text


def test_an_agent_that_may_not_read_what_it_found_says_so(
    client: TestClient, script: Script, fake: FakeMail, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Mail agent reported there was no mail with attachments. There was, in a folder hidden
    from the AI (2026-12-27)."""
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="cut the spending"))
    triaged(client, "Finance review")
    monkeypatch.setattr(signals, "hidden_threads", lambda _ctx, threads: set(threads))
    use = ToolCall("t1", "search_mail", {"query": "spending"})
    assert "Finance review" in use_tool(client, script, use)
    monkeypatch.setattr(signals, "asked_by_person", lambda *_: False)
    told = use_tool(client, script, use)
    assert "Finance review" not in told and "folders hidden from the AI" in told


# Documents and search


def test_an_uploaded_file_is_read_then_found_by_meaning(
    client: TestClient, model_here: None
) -> None:
    added = upload(client, "plan.txt", b"the holiday calendar")
    assert added["status"] == "pending"
    assert read(client, added["key"])["status"] == "ready"
    wait(lambda: all_indexed(client), "indexing")
    found = client.post("/api/queries/documents.list", json={"query": "vacation"}).json()
    assert [d["key"] for d in found["documents"]] == [added["key"]]


def test_removing_a_file_removes_it_from_search(client: TestClient, model_here: None) -> None:
    added = upload(client, "plan.txt", b"the holiday calendar")
    read(client, added["key"])
    wait(lambda: all_indexed(client), "indexing")
    client.post("/api/commands/documents.remove", json={"key": added["key"]})
    found = client.post("/api/queries/documents.list", json={"query": "vacation"}).json()
    assert found["documents"] == []
    current = semantic.engine()
    assert current is not None
    assert current.search("vacation", {"document"}, 10) == []


def test_texts_are_compared_with_each_other(client: TestClient, model_here: None) -> None:
    current = semantic.engine()
    assert current is not None
    # More than one batch, so each keeps its place.
    texts = [("budget", "vacation")[n % 2] for n in range(semantic.ALIKE_BATCH + 3)]
    scores = current.alike([*texts, "holiday"])
    assert scores is not None
    assert [round(score) for score in scores[-1]] == [n % 2 for n in range(len(texts))] + [1]
    assert current.alike([]) is None


# Reading files


def test_the_same_file_twice_is_one_document(client: TestClient) -> None:
    first = upload(client, "a.txt", b"the same content")
    second = upload(client, "b.txt", b"the same content")
    assert second["key"] == first["key"] and second["duplicate"] is True
    assert first["duplicate"] is False


@pytest.mark.parametrize(
    ("name", "data", "code"),
    [("empty.txt", b"", "document.empty"), ("setup.exe", b"MZ", "document.risky")],
)
def test_files_that_cant_be_kept_are_refused_plainly(
    client: TestClient, name: str, data: bytes, code: str
) -> None:
    refused = client.post("/api/documents/upload", params={"name": name}, content=data)
    assert refused.status_code == 422
    assert refused.json()["code"] == code
    assert name in refused.json()["message"]


@pytest.mark.parametrize(
    ("name", "data", "expected"),
    [
        ("scan.png", b"\x89PNG\r\n\x1a\n", "image"),
        ("broken.pdf", b"%PDF-1.4 this is not really a pdf", "failed"),
        ("old.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest", "failed"),
        ("mystery.xyz", b"\x00\x01\x02", "unsupported"),
    ],
)
def test_a_file_that_cant_be_read_says_why_and_stays_kept(
    client: TestClient, name: str, data: bytes, expected: str
) -> None:
    added = upload(client, name, data)
    done = read(client, added["key"])
    assert done["status"] == expected
    assert done["status_reason"]
    assert client.get("/api/documents/file", params={"key": added["key"]}).content == data


def test_text_in_other_encodings_is_read() -> None:
    assert extract_detail("a.txt", "예산 회의".encode("cp949")).text.strip() == "예산 회의"
    assert extract_detail("b.txt", "é".encode("utf-8-sig")).text == "é"
    assert extract_detail("c.html", b"<p>hello <b>there</b></p>").text.split() == ["hello", "there"]


def test_reading_runs_apart_so_a_bad_file_cant_take_the_app_down() -> None:
    found = extract_safely("broken.pdf", b"%PDF-1.4 nothing here")
    assert found.status == "failed"
    assert extract_safely("a.txt", b"hello").text == "hello"


def test_reading_ignores_another_python_set_up_on_the_computer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Without -I these would point the worker at a Python that isn't there, and it couldn't start.
    monkeypatch.setenv("PYTHONHOME", str(tmp_path / "other-python"))
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "other-python" / "Lib"))
    assert extract_safely("a.txt", "héllo".encode()).text == "héllo"


def test_a_file_that_failed_can_be_read_again(client: TestClient) -> None:
    added = upload(client, "plan.txt", b"walrus plan")
    read(client, added["key"])
    assert client.post("/api/commands/documents.readAgain", json={"key": added["key"]}).is_success
    assert read(client, added["key"])["status"] == "ready"


# Downloading


class Files(BaseHTTPRequestHandler):
    content: bytes = b""
    drop_after: int | None = None
    status_code = 200
    seen: list[tuple[str, str | None]]

    def do_GET(self) -> None:
        self.seen.append((self.path, self.headers.get("Range")))
        if self.status_code != 200:
            self.send_error(self.status_code)
            return
        start = int(self.headers.get("Range", "bytes=0-")[6:-1])
        body = self.content[start:]
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        limit = type(self).drop_after
        if limit is not None:
            # Once, like a dropped connection.
            type(self).drop_after = None
            self.wfile.write(body[:limit])
            self.wfile.flush()
            self.connection.close()
            return
        self.wfile.write(body)

    def log_message(self, *_: Any) -> None:
        pass


CONTENT = b"model bytes " * 100_000


def tiny(content: bytes = CONTENT) -> CatalogModel:
    item = ModelFile(
        "model.onnx", "onnx/model.onnx", len(content), hashlib.sha256(content).hexdigest()
    )
    return CatalogModel("tiny", "Tiny", "For tests.", "org/tiny", "abc", (item,))


@pytest.fixture
def mirror() -> Iterator[tuple[str, type[Files]]]:
    handler = type("Handler", (Files,), {"seen": [], "content": CONTENT})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", handler
    server.shutdown()


def NOTHING() -> None:
    pass


def test_the_model_comes_from_the_mirror_and_is_checked(
    tmp_path: Path, mirror: tuple[str, type[Files]]
) -> None:
    address, handler = mirror
    model = tiny()
    real_download(tmp_path, model, address, threading.Event(), NOTHING)
    assert (folder(tmp_path, model) / "model.onnx").read_bytes() == CONTENT
    assert handler.seen[0][0] == "/org/tiny/resolve/abc/onnx/model.onnx"
    assert downloader.is_complete(tmp_path, model)


def test_a_dropped_connection_carries_on_where_it_stopped(
    tmp_path: Path, mirror: tuple[str, type[Files]]
) -> None:
    address, handler = mirror
    handler.drop_after = 300_000
    model = tiny()
    real_download(tmp_path, model, address, threading.Event(), NOTHING)
    assert (folder(tmp_path, model) / "model.onnx").read_bytes() == CONTENT
    assert handler.seen[-1][1] is not None and handler.seen[-1][1] != "bytes=0-"


def test_a_wrong_file_is_thrown_away(tmp_path: Path, mirror: tuple[str, type[Files]]) -> None:
    address, handler = mirror
    handler.content = b"x" * len(CONTENT)
    model = tiny()
    with pytest.raises(downloader.DownloadFailed, match="didn't match"):
        real_download(tmp_path, model, address, threading.Event(), NOTHING)
    assert list(folder(tmp_path, model).iterdir()) == []


def test_a_blocked_network_says_what_to_do(tmp_path: Path) -> None:
    with pytest.raises(downloader.DownloadFailed, match="mirror"):
        real_download(tmp_path, tiny(), "http://127.0.0.1:9", threading.Event(), NOTHING)


def test_a_refusal_is_not_retried(tmp_path: Path, mirror: tuple[str, type[Files]]) -> None:
    address, handler = mirror
    handler.status_code = 403
    with pytest.raises(downloader.DownloadFailed, match="403"):
        real_download(tmp_path, tiny(), address, threading.Event(), NOTHING)
    assert len(handler.seen) == 1


def test_cancelling_stops_and_keeps_what_arrived(
    tmp_path: Path, mirror: tuple[str, type[Files]]
) -> None:
    address, _ = mirror
    stop = threading.Event()
    with pytest.raises(downloader.Cancelled):
        real_download(tmp_path, tiny(), address, stop, stop.set)
    assert downloader.bytes_present(tmp_path, tiny()) > 0
    assert not downloader.is_complete(tmp_path, tiny())


def test_imported_files_are_checked_too(tmp_path: Path) -> None:
    source = tmp_path / "usb"
    source.mkdir()
    (source / "model.onnx").write_bytes(CONTENT)
    home = tmp_path / "home"
    downloader.import_files(home, tiny(), source)
    assert downloader.is_complete(home, tiny())
    (source / "model.onnx").write_bytes(b"y" * len(CONTENT))
    other = tmp_path / "other"
    with pytest.raises(downloader.DownloadFailed):
        downloader.import_files(other, tiny(), source)


def test_mail_the_ai_never_sees_is_never_found_by_meaning(
    client: TestClient, fake: FakeMail, model_here: None
) -> None:
    """Item 6: the index uses the mail store's one test, so Automated mail is left out (it used to
    count only folders marked kept), a reply that names the person brings it back, and vectors
    already made for it go when the index next tidies."""
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Finance review", body="cut the spending"))
    fake.state.deliver(make_mail(subject="Build notice", body="budget pipeline green"))
    wait(lambda: all_indexed(client) and status(client)["total"] == 2, "indexing")
    found = semantic.engine()
    assert found is not None
    notice = thread_named(client, "Build notice")["id"]
    with found.db.transaction() as tx:
        tx.execute("UPDATE threads SET category = 'Automated' WHERE id = ?", (notice,))
    wait(lambda: status(client)["total"] == 1, "Automated mail to leave the index's count")
    found._tidy()
    assert [h["thread"]["subject"] for h in search(client, "finance")] == ["Finance review"]
    with found.db.transaction() as tx:
        tx.execute("UPDATE threads SET named = 'Asha' WHERE id = ?", (notice,))
    wait(lambda: status(client)["total"] == 2, "a reply naming the person to bring it back")
