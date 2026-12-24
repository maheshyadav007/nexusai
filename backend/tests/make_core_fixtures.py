"""Writes one small file of each kind the reader must open, for the core mailbox's attachments.

    uv run python tests/make_core_fixtures.py

Each file carries a known phrase, so a test can check the reader shows the file's real text.
Output: frontend/e2e/fixtures/core/ (committed; rerun only to change them).
"""

import base64
import io
from pathlib import Path

import docx
import openpyxl
import pptx
import pypdf
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[2] / "frontend" / "e2e" / "fixtures" / "core"
PHRASE = "Quarterly vendor review"


def pdf(text: str, size: int = 18) -> bytes:
    """A one-page PDF, written by hand: no library writes text PDFs here."""
    lines = " T* ".join(f"({line}) Tj" for line in text.split("\n"))
    stream = f"BT /F1 {size} Tf 24 TL 72 720 Td {lines} ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    return bytes(out)


def agreement(*, password: str = "") -> bytes:
    """Two pages of text and a signed last page that is only a picture."""
    writer, out = pypdf.PdfWriter(), io.BytesIO()
    signed = Image.new("RGB", (1240, 1754), "white")
    pen = ImageDraw.Draw(signed)
    pen.text((150, 200), "Signed for the Customer", fill="black", font_size=48)
    pen.text((150, 300), "Dana Moss, 3 November 2026", fill="black", font_size=48)
    scan = io.BytesIO()
    signed.save(scan, "PDF", resolution=150)
    first = (
        "Supply agreement\n\n1. Parties\nHarbour Paper supplies the Customer with paper and card."
    )
    second = (
        "5. Price\nPrices are fixed for the first 12 months.\nAfter that the Supplier may raise prices"
        " once a year,\nby no more than 4%, with 60 days notice in writing.\n6. Payment\n"
        "Invoices are payable within 30 days."
    )
    for data in (pdf(first, 12), pdf(second, 12), scan.getvalue()):
        writer.append(io.BytesIO(data))
    if password:
        writer.encrypt(password, algorithm="RC4-128")
    writer.write(out)
    return out.getvalue()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "review.pdf").write_bytes(pdf(f"{PHRASE} PDF"))

    (OUT / "agreement.pdf").write_bytes(agreement())
    (OUT / "locked.pdf").write_bytes(agreement(password="made-up"))

    document = docx.Document()
    document.add_heading(f"{PHRASE} DOCX", level=1)
    document.add_paragraph("Three vendors met the target this quarter.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Vendor", "Score"
    table.cell(1, 0).text, table.cell(1, 1).text = "Acme", "92"
    document.save(OUT / "review.docx")

    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Vendor", "Score"])
    sheet.append(["Acme", 92])
    sheet.append([f"{PHRASE} XLSX", None])
    book.save(OUT / "review.xlsx")

    deck = pptx.Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = f"{PHRASE} PPTX"
    slide.placeholders[1].text = "Acme scored 92"
    deck.save(OUT / "review.pptx")

    (OUT / "review.html").write_text(
        f"<html><body><h1>{PHRASE} HTML</h1><p>Acme scored <b>92</b>.</p><script>document.title='HACKED'</script></body></html>"
    )
    (OUT / "review.txt").write_text(f"{PHRASE} TXT\nAcme scored 92.\n")
    # A 1x1 PNG, padded past the size below which pictures count as logos and are hidden.
    (OUT / "chart.png").write_bytes(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        + bytes(range(256)) * 160
    )


if __name__ == "__main__":
    main()
