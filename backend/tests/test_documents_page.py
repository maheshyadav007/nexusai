"""The Documents page: who a file is from, the line a search found, folders, and pictures of pages."""

import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader, PdfWriter

from fake_mail import FakeMail, make_mail
from nexusai.modules.documents import pages
from test_documents_panels_pst import (  # noqa: F401
    app_config,
    client,
    connect,
    docx_bytes,
    fake,
    library,
    pdf_bytes,
    pptx_bytes,
    upload,
    wait,
)


@pytest.fixture(autouse=True)
def nothing_kept() -> None:
    pages._kept.clear()
    pages._looks.clear()


def ask(client: TestClient, name: str, **fields: Any) -> dict[str, Any]:  # noqa: F811
    answer = client.post(f"/api/queries/{name}", json=fields)
    assert answer.status_code == 200, answer.text
    result: dict[str, Any] = answer.json()
    return result


def do(client: TestClient, command: str, **fields: Any) -> int:  # noqa: F811
    return client.post(f"/api/commands/{command}", json=fields).status_code


def book(*texts: str, turned: int = 0) -> bytes:
    writer = PdfWriter()
    for text in texts:
        page = PdfReader(io.BytesIO(pdf_bytes(text))).pages[0]
        writer.add_page(page.rotate(turned) if turned else page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def picture(width: int, height: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", (width, height), (0, 0, 0, 0)).save(out, "PNG")
    return out.getvalue()


def test_a_file_is_found_by_who_sent_it_and_says_so(client: TestClient, fake: FakeMail) -> None:  # noqa: F811
    connect(client, fake)
    for sender, name in (
        ("Meera Iyer <mi@x.example>", "rates.docx"),
        ("bills@x.example", "b.docx"),
    ):
        data = docx_bytes("Between us.\nThe agreed price list is final.")
        fake.state.deliver(make_mail(name, sender, attachments=[(name, "application/zip", data)]))
    wait(lambda: library(client, query="agreed")["total"] == 2, "both to be read")
    assert library(client, limit=1)["total"] == 2
    rows = {row["name"]: row["from_name"] for row in library(client)["documents"]}
    assert rows == {"rates.docx": "Meera Iyer", "b.docx": "bills@x.example"}
    for words in ("meera", "Iyer rates", "mi@x.example"):
        assert [d["name"] for d in library(client, query=words)["documents"]] == ["rates.docx"]
    found = library(client, query="price list")["documents"]
    assert {d["line"] for d in found} == {"The agreed price list is final."}
    # Found by its sender alone, there's no line to show.
    assert library(client, query="meera")["documents"][0]["line"] is None


def test_a_line_found_far_into_a_long_one_starts_near_the_words(client: TestClient) -> None:  # noqa: F811
    upload(client, "long.txt", ("lorem ipsum dolor " * 40 + "the walrus clause applies").encode())
    row = wait(lambda: library(client, query="walrus")["documents"], "the text")[0]
    assert row["line"].index("walrus") < 40 and not row["line"].startswith("orem")


def test_folders_are_renamed_and_removed_with_their_files_kept(client: TestClient) -> None:  # noqa: F811
    key = upload(client, "a.txt", b"x")["key"]
    upload(client, "b.txt", b"y")
    do(client, "documents.saveFolders", folders=["Legal", "Finance"])
    do(client, "documents.update", key=key, folder="Legal", tags=["kept"])
    assert do(client, "documents.renameFolder", name="Legal", to="Finance") == 409
    assert do(client, "documents.renameFolder", name="Gone", to="New") == 404
    assert do(client, "documents.renameFolder", name="Legal", to="  Contracts ") == 200
    assert library(client)["folders"] == ["Contracts", "Finance"]
    assert [d["key"] for d in library(client, filed=True)["documents"]] == [key]
    assert do(client, "documents.removeFolder", name="Contracts") == 200
    after = library(client, filed=False)
    assert after["folders"] == ["Finance"] and after["total"] == 2
    assert next(d for d in after["documents"] if d["key"] == key)["tags"] == ["kept"]


def test_the_total_counts_what_isnt_shown(client: TestClient) -> None:  # noqa: F811
    for number in range(5):
        upload(client, f"{number}.txt", str(number).encode())
    found = library(client, limit=2)
    assert len(found["documents"]) == 2 and found["total"] == 5


def test_a_pdf_page_is_drawn_once_with_the_words_marked(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key = upload(client, "a.pdf", book("first page", "nothing here", "the walrus price"))["key"]
    look = ask(client, "documents.look", key=key)
    assert look["page"] == 0 and len(look["pages"]) == 3
    assert look["pages"][0] == {"width": 300, "height": 100}
    found = ask(client, "documents.look", key=key, query="walrus", large=True)
    assert found["page"] == 2 and len(found["marks"]) == 1
    text = ask(client, "documents.pageText", key=key, page=2, query="walrus")
    assert text["lines"][0]["text"] == "the walrus price"
    line, mark = text["lines"][0], text["marks"][0]
    # The words stand at the bottom of this page, and the mark is inside its line.
    assert line["y"] > 0.7 and line["x"] < mark["x"] < line["x"] + line["width"]

    monkeypatch.setattr(pages, "_draw", lambda *_: pytest.fail("drawn again"))
    shown = client.get("/api/documents/page", params={"key": key, "page": 2, "large": True})
    assert shown.headers["cache-control"] == "no-store"
    assert Image.open(io.BytesIO(shown.content)).size == (1440, 480)


def test_a_turned_page_keeps_its_words_in_place(client: TestClient) -> None:  # noqa: F811
    key = upload(client, "a.pdf", book("sideways", turned=90))["key"]
    assert ask(client, "documents.look", key=key)["pages"] == [{"width": 100, "height": 300}]
    line = ask(client, "documents.pageText", key=key, page=0)["lines"][0]
    # Turned a quarter right, what stood at the bottom left is at the top left, reading down.
    assert line["x"] < 0.3 and line["y"] < 0.1 and line["height"] > line["width"] / 3


def test_other_files_show_a_picture_or_their_text(client: TestClient) -> None:  # noqa: F811
    photo = upload(client, "a.png", picture(3000, 1500))["key"]
    look = ask(client, "documents.look", key=photo)
    assert look["kind"] == "image" and look["pages"][0]["width"] == 400
    note = upload(client, "n.md", b"# Plan\n\nTwo days.")["key"]
    wait(lambda: ask(client, "documents.look", key=note)["text"], "the text")
    assert ask(client, "documents.look", key=note)["pages"] == []
    # PowerPoint saves a small picture of its first slide, which is only good enough beside a line.
    slides = upload(client, "s.pptx", pptx_bytes("Vendor review"))["key"]
    assert ask(client, "documents.look", key=slides)["pages"]
    assert ask(client, "documents.look", key=slides, large=True)["pages"] == []


@pytest.mark.parametrize("data", [b"%PDF-1.4 broken", b"not a pdf"])
def test_a_broken_file_has_no_picture_and_no_error(client: TestClient, data: bytes) -> None:  # noqa: F811
    key = upload(client, "a.pdf", data)["key"]
    assert ask(client, "documents.look", key=key)["pages"] == []
    assert client.get("/api/documents/page", params={"key": key}).status_code == 404
    assert client.get("/api/documents/page", params={"key": "m:x:y"}).status_code == 404


def test_a_blocked_file_is_never_drawn(client: TestClient, fake: FakeMail) -> None:  # noqa: F811
    connect(client, fake)
    fake.state.deliver(make_mail(attachments=[("run.exe", "application/octet-stream", b"MZ")]))
    row = wait(lambda: library(client, source="email")["documents"], "attachment")[0]
    assert ask(client, "documents.look", key=row["key"])["pages"] == []
    assert client.get("/api/documents/page", params={"key": row["key"]}).status_code == 404


def test_only_so_much_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pages, "KEPT_BYTES", 1)
    for name in ("a", "b"):
        pages.look(name, "small", None, [], lambda: ("a.pdf", pdf_bytes("x")))
    assert len(pages._kept) == 1
