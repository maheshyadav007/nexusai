# ruff: noqa: F811
"""What Posty can read of each kind of file (docs/READ_FILES_PLAN.md): what the model is handed,
that whatever is missing is said, and the words an answer rests on. Files and models are made up."""

import io
from dataclasses import replace
from pathlib import Path
from typing import Any

import docx
import openpyxl
import pptx
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pptx.util import Inches
from pypdf import PdfReader, PdfWriter

from fake_mail import FakeMail, make_mail
from make_core_fixtures import pdf
from nexusai.modules.agent import pictures, proof, tools
from nexusai.modules.agent.citations import MARKER, PARTIAL
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import Picture, TextChunk, ToolCall
from nexusai.modules.mail import pdf_pages
from nexusai.modules.mail.extract import extract_detail
from test_agent_work import Script, triaged, wait
from test_chat_engine import (  # noqa: F401
    app_config,
    chat,
    client,
    connect,
    fake,
    new_session,
    script,
    status,
    view,
)
from test_pictures import attach, opened, picture

WORDS = "The supplier may raise prices once a year with 60 days notice in writing to the customer"


@pytest.fixture
def seeing(script: Script) -> Script:
    script.sees = True  # type: ignore[attr-defined]
    script.default = [TextChunk("ok")]
    return script


def scanned(pages: int = 1) -> bytes:
    sheets = [Image.new("RGB", (400, 560), "white") for _ in range(pages)]
    for number, sheet in enumerate(sheets, 1):
        # Page n has n black bars, to tell them apart once drawn.
        for bar in range(number):
            ImageDraw.Draw(sheet).rectangle((40, 20 + bar * 40, 360, 40 + bar * 40), fill="black")
    out = io.BytesIO()
    sheets[0].save(out, "PDF", save_all=True, append_images=sheets[1:])
    return out.getvalue()


def joined(*files: bytes, password: str = "") -> bytes:
    writer, out = PdfWriter(), io.BytesIO()
    for file in files:
        for page in PdfReader(io.BytesIO(file)).pages:
            writer.add_page(page)
    if password:
        writer.encrypt(password, algorithm="RC4-128")
    writer.write(out)
    return out.getvalue()


def bars(shown: Picture) -> int:
    sheet = opened(shown.data).convert("L")
    across = sheet.width // 2
    dark = [sheet.getpixel((across, y)) < 128 for y in range(sheet.height)]  # type: ignore[operator]
    return sum(now and not before for before, now in zip([False, *dark], dark, strict=False))


def asked(script: Script) -> Any:
    return [m for m in script.requests[-1].messages if m.role == "user"][-1]


# What's in the text


def test_pages_without_words_are_named_and_blank_ones_arent() -> None:
    blank = PdfWriter()
    blank.add_blank_page(400, 560)
    empty = io.BytesIO()
    blank.write(empty)
    mixed = joined(pdf(WORDS), scanned(2), empty.getvalue(), pdf(WORDS), scanned())
    found = extract_detail("contract.pdf", mixed)
    assert found.status == "ready" and "[Page 1]" in found.text and "[Page 5]" in found.text
    assert found.reason and found.reason.startswith("Pages 2–3, 6 are pictures.")
    assert extract_detail("text.pdf", pdf(WORDS)).reason is None
    whole = extract_detail("scan.pdf", scanned())
    assert whole.status == "no_text" and whole.reason and "This is a scan" in whole.reason


def test_a_scan_with_only_an_apps_stamp_counts_as_a_picture() -> None:
    writer = PdfWriter()
    writer.append(io.BytesIO(scanned()))
    writer.pages[0].merge_page(PdfReader(io.BytesIO(pdf("Scanned by an app"))).pages[0])
    out = io.BytesIO()
    writer.write(out)
    assert pdf_pages.survey(out.getvalue()) == pdf_pages.Pages(1, (1,))


def test_slides_give_their_tables_groups_and_notes() -> None:
    deck = pptx.Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    box = (Inches(1), Inches(1), Inches(4), Inches(1))
    table = slide.shapes.add_table(2, 2, *box).table
    for at, text in enumerate(["Vendor", "Price", "Acme", "4,200"]):
        table.cell(at // 2, at % 2).text = text
    group = slide.shapes.add_group_shape()
    group.shapes.add_textbox(*box).text_frame.text = "Inside a group"
    slide.shapes.add_picture(io.BytesIO(picture()), *box[:2])
    slide.notes_slide.notes_text_frame.text = "Ask about the discount"
    out = io.BytesIO()
    deck.save(out)
    text = extract_detail("deck.pptx", out.getvalue()).text
    for part in ("| Acme | 4,200 |", "Inside a group", "[Picture]", "Ask about the discount"):
        assert part in text


def test_word_gives_its_header_once_and_marks_pictures() -> None:
    document = docx.Document()
    document.sections[0].header.paragraphs[0].text = "Draft 3, confidential"
    document.add_paragraph("Before the chart")
    document.add_picture(io.BytesIO(picture()))
    document.add_section()
    out = io.BytesIO()
    document.save(out)
    text = extract_detail("plan.docx", out.getvalue()).text
    assert text.count("Draft 3, confidential") == 1 and "[Picture]" in text


def test_a_formula_without_a_saved_result_shows_itself() -> None:
    book = openpyxl.Workbook()
    book.active.append([2, 3, "=A1+B1"])  # type: ignore[union-attr]
    out = io.BytesIO()
    book.save(out)
    assert "2\t3\t=A1+B1" in extract_detail("sums.xlsx", out.getvalue()).text


# Attached in a chat


def test_a_scan_attached_in_a_chat_is_seen_page_by_page(client: TestClient, seeing: Script) -> None:
    session = new_session(client)
    key = attach(client, session, "contract.pdf", scanned(7))
    wait_read(client, key)
    chat(client, session, "What does it say?")
    message = asked(seeing)
    assert [bars(p) for p in message.pictures] == [1, 2, 3, 4, 5]
    assert "Pages 1–5 of 7" in message.text and "read_document with pages=[6, 7]" in message.text
    # The next message still has them, and a second look at two more adds to them.
    seeing.replies = [
        [ToolCall("r", "read_document", {"key": key, "pages": [6, 7]})],
        [TextChunk("Done")],
    ]
    chat(client, session, "And the rest?")
    wait(lambda: status(client, session) == "done", "the answer")
    tool = seeing.requests[-1].messages[-1]
    assert tool.role == "tool" and [bars(p) for p in tool.pictures] == [6, 7]


def wait_read(client: TestClient, key: str) -> None:
    def ready() -> bool:
        rows = current().db.fetch_all("SELECT status FROM documents WHERE id = ?", (int(key[2:]),))
        return bool(rows) and rows[0]["status"] != "pending"

    wait(ready, "the file to be read")


@pytest.mark.parametrize(
    ("name", "data", "said"),
    [
        ("locked.pdf", joined(pdf(WORDS), password="secret"), "has a password"),
        ("broken.pdf", b"%PDF-1.4 nothing more", "damaged"),
        ("photo.heic", b"\0\0\0\x18ftypheic", "HEIC photo"),
        ("logo.svg", b"<svg xmlns='http://www.w3.org/2000/svg'><text>Hi</text></svg>", "Hi"),
        ("long.txt", b"word " * 8000, "read_document with key="),
    ],
)
def test_what_cant_be_read_is_said(
    client: TestClient, seeing: Script, name: str, data: bytes, said: str
) -> None:
    session = new_session(client)
    wait_read(client, attach(client, session, name, data))
    chat(client, session, "What does it say?")
    message = asked(seeing)
    assert said in message.text and name in message.text and not message.pictures


def test_a_tiff_is_shown_and_its_other_pages_named(client: TestClient, seeing: Script) -> None:
    out = io.BytesIO()
    sheet = Image.new("RGB", (60, 40), "blue")
    sheet.save(out, "TIFF", save_all=True, append_images=[sheet])
    session = new_session(client)
    key = attach(client, session, "fax.tif", out.getvalue())
    chat(client, session, "What does it say?")
    message = asked(seeing)
    assert len(message.pictures) == 1 and pictures.FIRST_ONLY.format(key=key) in message.text


def test_a_model_that_cant_see_is_told_about_a_scan(client: TestClient, script: Script) -> None:
    script.default = [TextChunk("ok")]
    session = new_session(client)
    key = attach(client, session, "contract.pdf", scanned(2))
    wait_read(client, key)
    chat(client, session, "What does it say?")
    message = asked(script)
    assert not message.pictures
    assert pictures.CANT_SEE.format(key=f"{key}#p1, {key}#p2") in message.text


# In mail


def test_a_scan_and_a_pasted_picture_in_mail_are_seen(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    noise = io.BytesIO()
    Image.effect_noise((400, 300), 90).convert("RGB").save(noise, "PNG")
    raw = make_mail(
        subject="Signed contract",
        attachments=[
            ("contract.pdf", "application/pdf", joined(pdf(WORDS), scanned(2))),
            ("board.png", "image/png", noise.getvalue()),
        ],
    ).replace(
        b'Content-Disposition: attachment; filename="board.png"',
        b'Content-Disposition: inline; filename="board.png"',
    )
    fake.state.deliver(raw)
    thread = triaged(client, "Signed contract")["id"]
    wait(lambda: status(client, "mail-agent") == "done", "triage")
    parts = current().db.fetch_all("SELECT message, part_index, filename, kind FROM message_parts")
    keys = {p["filename"]: f"m:{p['message']}:{p['part_index']}" for p in parts}
    assert {p["filename"]: p["kind"] for p in parts}["board.png"] == "inline"
    script.sees = True  # type: ignore[attr-defined]
    script.replies = [
        [ToolCall("t", "read_thread", {"thread_ids": [thread]})],
        [ToolCall("a", "read_document", {"key": keys["contract.pdf"]})],
        [ToolCall("b", "read_document", {"key": keys["board.png"]})],
        [TextChunk("Done")],
    ]
    session = new_session(client)
    chat(client, session, "What did Priya sign?")
    wait(lambda: status(client, session) == "done", "the answer")
    listed, contract, board = [m for m in script.requests[-1].messages if m.role == "tool"]
    assert keys["contract.pdf"] in listed.text and keys["board.png"] in listed.text
    # Its first page is text, and its last two are looked at.
    assert "raise prices once a year" in contract.text and "Pages 2–3 of 3" in contract.text
    assert [bars(p) for p in contract.pictures] == [1, 2]
    assert len(board.pictures) == 1


def test_judging_new_mail_never_sends_pictures(client: TestClient, seeing: Script) -> None:
    ctx = current().ctx
    key = attach(client, new_session(client), "contract.pdf", scanned())
    wait_read(client, key)
    assert not tools._may_look(ctx, new_session(client), key, judging=True)
    said, shown = tools.document_said(ctx, key, looks=False)
    assert not shown and "This is a scan" in said


def test_a_small_screenshot_isnt_taken_for_a_logo() -> None:
    from nexusai.kernel.config import load_config
    from nexusai.modules.mail.attachments import classify
    from nexusai.modules.mail.parse import parse_message

    def kind(size: tuple[int, int], name: str = "error.png") -> str:
        raw = make_mail(attachments=[(name, "image/png", picture(size=size))])
        return classify(parse_message(raw).parts[0], 1, load_config().mail)

    assert kind((1200, 900)) == "attachment"
    # Outlook names what's pasted image001.png, a screenshot and a footer's logo alike.
    assert kind((1200, 900), "image001.png") == "attachment"
    assert kind((300, 90), "image001.png") == kind((1200, 900), "banner.png") == "signature"
    assert kind((600, 120)) == "signature" and kind((200, 200)) == "signature"
    raw = make_mail(attachments=[("error.png", "image/png", picture(size=(1200, 900)))])
    part = replace(parse_message(raw).parts[0], sides=(0, 0))
    assert classify(part, 1, load_config().mail) == "signature"


def test_pictures_and_pages_have_their_own_limits() -> None:
    from nexusai.modules.agent.providers import Message

    pages = [f"u:1#p{n}" for n in range(1, 13)]
    said = [Message("user", picture_keys=["u:9", *pages]), Message("tool", picture_keys=["u:1#p3"])]
    chosen = pictures._chosen(said)
    assert (0, "u:9") in chosen and (1, "u:1#p3") in chosen and (0, "u:1#p3") not in chosen
    assert sum("#p" in ref for _, ref in chosen) == pictures.PAGES_SENT


def test_read_file_reads_a_pdf_by_its_path(
    client: TestClient, seeing: Script, app_config: Any
) -> None:
    folder: Path = app_config.home / "artifacts"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "terms.pdf").write_bytes(pdf(WORDS))
    (folder / "photo.png").write_bytes(picture())
    seeing.replies = [
        [ToolCall("a", "read_file", {"path": str(folder / "terms.pdf")})],
        [ToolCall("b", "read_file", {"path": str(folder / "photo.png")})],
        [TextChunk("Done")],
    ]
    session = new_session(client)
    chat(client, session, "Read them")
    wait(lambda: status(client, session) == "done", "the answer")
    terms, photo = [m.text for m in seeing.requests[-1].messages if m.role == "tool"]
    assert "raise prices once a year" in terms and "%PDF" not in terms
    assert "no text to read here" in photo


# The words an answer rests on

TEXT = (
    "[Page 1]\nPrices are fixed for 12 months.\n\n[Page 2]\nAfter that the Supplier may raise\n"
    "prices once a year, with 60 days’ notice.\n\n[Page 3]\n| Item | Fee |\n| --- | --- |\n"
    "| Setup | 4,200 |\nPrices are fixed for 12 months."
)


def test_the_words_are_found_where_they_stand() -> None:
    found = proof.place(TEXT, "p2", "supplier may raise prices once a year, with 60 days' notice")
    assert found.page == "p2" and found.before == "After that the "
    assert found.words == "Supplier may raise\nprices once a year, with 60 days’ notice"
    assert found.after == "."
    # A wrong page is put right by the words.
    assert proof.place(TEXT, "p1", "once a year").page == "p2"
    assert proof.place(TEXT, "p3", "Setup 4,200").words == "Setup · 4,200"


@pytest.mark.parametrize(
    ("page", "words"),
    [
        ("p2", "raise prices twice a year"),
        # On two pages, and no page says which.
        (None, "Prices are fixed for 12 months"),
        # "0 days" is inside "60 days", and isn't what it says.
        ("p2", "0 days’ notice"),
        ("p2", "a"),
    ],
)
def test_words_that_arent_there_or_are_unclear_show_no_lines(page: str | None, words: str) -> None:
    found = proof.place(TEXT, page, words)
    assert not found.words and found.page == page


def test_an_answer_carries_each_place_it_points_to(client: TestClient, seeing: Script) -> None:
    session = new_session(client)
    key = attach(client, session, "terms.pdf", joined(pdf(WORDS), pdf("Payment is due"), scanned()))
    wait_read(client, key)
    # Streamed in pieces that cut the marker, as a model sends it.
    said = f'Yearly [doc:{key}#p1 "once a year"], signed [doc:{key}#p3]. See [doc:{key}#p2 "made up words"].'
    seeing.replies = [
        [ToolCall("r", "read_document", {"key": key})],
        [TextChunk(said[at : at + 5]) for at in range(0, len(said), 5)],
    ]
    chat(client, session, "When can they raise prices?")
    wait(lambda: status(client, session) == "done", "the answer")
    answer = view(client, session)["messages"][-1]
    words = "".join(p["text"] for p in answer["parts"] if p["type"] == "text")
    assert words == "Yearly [1](#cite-1-1), signed [1](#cite-1-2). See [1](#cite-1-3)."
    (source,) = next(p for p in answer["parts"] if p["type"] == "data-sources")["data"]["sources"]
    places = [(p["page"], p["words"]) for p in source["places"]]
    assert places == [("p1", "once a year"), ("p3", ""), ("p2", "")]


def test_a_file_attached_in_the_chat_can_be_cited_without_opening_it(
    client: TestClient, seeing: Script
) -> None:
    session = new_session(client)
    key = attach(client, session, "terms.pdf", pdf(WORDS))
    wait_read(client, key)
    # What a real model did (2026-12-24): it had the text already, so it called no tool.
    seeing.replies = [[TextChunk(f'Yearly [doc:{key}#p1 "once a year"].')]]
    chat(client, session, "When can they raise prices?")
    wait(lambda: status(client, session) == "done", "the answer")
    parts = view(client, session)["messages"][-1]["parts"]
    assert "".join(p["text"] for p in parts if p["type"] == "text") == "Yearly [1](#cite-1-1)."
    (source,) = next(p for p in parts if p["type"] == "data-sources")["data"]["sources"]
    assert source["places"][0]["words"] == "once a year"


def test_a_marker_with_words_waits_until_its_whole() -> None:
    whole = '[doc:m:4:2#p3 "payable within 30 days"]'
    assert MARKER.fullmatch(whole)
    assert all(PARTIAL.search(whole[:size]) for size in range(1, len(whole)))
    assert not PARTIAL.search("[doc:m:4:2#p3 and more")
