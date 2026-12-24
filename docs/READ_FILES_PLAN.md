# Posty reads files and images

Status, 2026-12-24: **steps 1 to 3 built, tested with made-up files on a made-up model, and tried on ChatGPT's GPT-6 Luna at Medium.** Claude and Gemini haven't been tried. This finishes steps 2 and 4 of [`IMAGES_PLAN.md`](IMAGES_PLAN.md).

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
| Small screenshot in a mail, under 30 KB, or under 200 KB when pasted from Outlook | Taken for a logo | Kept, from 600 × 300 pixels. New mail only |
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

## On a real model, 2026-12-24

`evals/files_eval.py`, GPT-6 Luna at Medium, made-up files, with the person's OK. About a million tokens over eight runs; ChatGPT reported no change in the plan's use.

- **Reading worked.** Every scan, the scanned signature, page 6 of a seven-page scan and the scan in mail were read right each time they were asked about. Once, asked about something else, it called the signature page unreadable. It said a PDF was locked, and that a fee wasn't in the file, without making one up.
- **It found three faults the made-up model couldn't, now fixed:** a file attached in the chat could never be cited; a screenshot pasted from Outlook (`image001.png`, under 200 KB) was taken for a logo and hidden; and Posty had to look for `read_document` before using it.
- **The exact lines don't always come.** For the clause, since the first fix, it copied the words in 4 of 6 runs, named only the file once, and named the wrong page once. The words sent with a scanned page were changed after that; the wrong page hasn't come back in 3 runs.
- **The pasted screenshot** was read in 4 of 5 runs since its fix. In the other, the model's search didn't find the mail and it asked.
