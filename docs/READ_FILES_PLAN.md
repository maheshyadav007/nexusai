# Posty reads files and images

Status, 2026-12-24: **steps 1 to 3 built, tested with made-up files and a made-up model, not yet on a real one.** This finishes steps 2 and 4 of [`IMAGES_PLAN.md`](IMAGES_PLAN.md).

**Decided by the person, 2026-12-24:** the multimodal model reads documents, scans and pictures, from mail as well as uploaded. So there is no text reader (OCR) on the computer.

## What was missing, and what happens now

| File | Before | Now |
|---|---|---|
| Scan, or a PDF with some scanned pages | Empty, or those pages silently missing | The pages without words are shown as pictures, 5 at a time, and Posty is told which. A page with only a scanning app's stamp counts as a scan |
| Locked, damaged or too large file | An empty document | The reason, on the file's chip and to Posty |
| HEIC photo | An empty document | Posty is told, and says a JPG or PNG works |
| TIFF | An empty document | Shown. If it has more pages, only the first, and Posty is told |
| Long file attached in a chat | Cut at 20,000 characters | The first part, with how to read the next |
| PowerPoint tables, groups and notes; Word headers and footers; Excel formulas without a saved result | Left out | Read |
| Pictures and charts inside Word and PowerPoint | Left out | Their place is marked, and Posty is told it can't see them |
| Picture attached to a mail | "Can't be read yet" | Shown |
| Picture pasted in a mail | Not listed, and "no longer exists" | Listed and shown |
| Small screenshot in a mail, under 30 KB | Taken for a logo | Kept, from 600 × 300 pixels. New mail only |
| PDF, Word or picture opened by path | Raw bytes | Its text, or why there is none |

## How

- **Pages** are found and drawn by `mail/pdf_pages.py` (pypdfium2) in a process of its own, then sent like any attached picture. One format for ChatGPT, Claude and Gemini.
- **Which pictures go** is handed over by the tool beside its words (`artifact`), never read out of text: a mail could otherwise name a file and have it sent.
- **Limits:** 5 pages an answer, the 10 newest pages and 3 newest pictures in view, 14 MB together. What isn't shown is said in words.
- **When:** only when Posty opens the file, or the person attaches it. Judging new mail never sends pictures. In mail a folder keeps from the AI, only when the person asks.
- **Proof:** Posty copies the few words that prove a statement into its marker, `[doc:u:3#p2 "within 30 days"]`. `agent/proof.py` finds them in the document. Words that aren't there, or are there twice, show no lines. If they're on another page than Posty said, the page is put right. A scan has no words to find, so only its page is named.

**What leaves the computer:** the pages and pictures Posty opens go to the chosen model, and details in them aren't masked, as decided 2026-12-23.

## Left out

- **Search inside scans and pictures.** It needs their words, which nothing on the computer reads.
- **To-dos from files.** Waits for the to-do list (PR 1) to merge. Asking Posty for them in a chat works as for anything else it has read.
- **Files shared in rooms.** Nothing fetches them yet.
- **Marking the words in the opened file.** The opened view belongs to the Documents page redesign, which can mark words; the source already carries them.
- **The right-click menu on a mail attachment**, from the mockups.
- **Files read before this update** keep their old text (slides without tables) until Read it again. Scanned pages are found either way.

## Still to check

A short try on real ChatGPT, Claude and Gemini with made-up files: that they read a scanned page well, and that they copy the proving words exactly. It uses the allowance, so only with the person's OK.
