# Posty reads files and images

Status, 2026-12-24: **proposed, nothing built.** Pictures: `output/read-files-mockup/`. This takes over steps 2 and 4 of [`IMAGES_PLAN.md`](IMAGES_PLAN.md).

## What Posty can read today

Tried on a test copy with small made-up files and a made-up model, looking at exactly what the model was handed. Rooms were checked in the code only.

| File | Result |
|---|---|
| PDF with text, Word, Excel, PowerPoint (plain slide text) | Works |
| PNG, JPG, WEBP attached in a chat | The picture is sent, when the model can see. Otherwise the model is told it wasn't |
| Scan, locked or damaged PDF, HEIC or TIFF photo, attached in a chat | **Silent.** The model gets an empty document and no reason (`resolve_context` in `agent/runtime.py` drops `status_reason`) |
| PDF where one page is a scan | **Silent.** That page is missing, in chat and in `read_document` (`read_pdf` skips pages with no text) |
| Long file attached in a chat | **Silent.** Cut at 20,000 characters. `read_document` pages properly |
| PowerPoint tables, grouped shapes, notes and pictures; Word headers and pictures; Excel formulas saved without a result | **Silent.** Left out |
| Scan or picture attached to a mail | Posty is told it can't be read |
| Picture pasted in a mail | **Silent.** Not listed by `read_thread`, and `read_document` says it no longer exists |
| Picture under 30 KB attached to a mail | **Silent.** Taken for a logo (`signature_max_bytes`), even a 1200×900 screenshot |
| PDF, Word or picture opened by path with `read_file` | Fails: raw bytes, no hint to use another tool |
| File shared in a room | **Silent.** `store.line` gives Posty the message text and not the file; the Matrix reader fetches no files |

## What would stand out, in order

1. **The proof is in the answer.** Pointing at a source number shows the exact lines, cut from the page. A click opens the page there. Size: medium.
2. **Nothing is skipped silently.** Every page is read or named as not read, to the person and to the model. Size: small to medium, and everything else rests on it.
3. **To-dos from a photo or file**, each leading back to its line. Size: small, after 1 and 2 and the to-do list (PR 1).
4. **Search finds words inside pictures and scans.** Size: small, once pictures are read on this computer.

Later: comparing two versions of a file.

## How

- **A reader on this computer** finds the words in scans and pictures, and where each word is. It gives search its text, gives the marks their place, and gives a model that can't see something to work from. The candidate is an OCR model on `onnxruntime`, which the app already ships; one reader for Windows and Mac. Its size, speed, Korean and licence are measured before it's chosen.
- **The model still looks at the picture** when it can see, for charts, layout and handwriting.
- **The mark is found by code, never by the model.** The model names the page and quotes the words; code finds the quote in the page. No match means no mark, and the page opens unmarked.
- **Pages are drawn by the app**, because the browser's PDF viewer can't be marked. Needs a PDF drawing library, chosen with the reader.
- Page citations (`[doc:key#p2]`) already work and are reused.

**What leaves the computer:** the pages and pictures Posty looks at go to the chosen model, and details in a picture aren't masked, as for attached pictures today. The new reader sends nothing.

## Steps

| Step | What | Tested by |
|---|---|---|
| 1 | Close the silent gaps in the table | One small file of each kind; the test checks what the model was handed |
| 2 | The reader, scans, photos and search | Made-up scans, tilted, blurred, Korean, handwritten: words found, and unreadable pages named |
| 3 | The proof: the cut-out and the marked page | The mark covers the right words; a made-up quote gets no mark |
| 4 | To-dos from files | Each to-do opens its file at its line |
| 5 | Files shared in rooms | The made-up Matrix server |

Each step adds its rows to the core feature list with a check. A short try on the real models comes last, on made-up files, only with the person's OK because it uses the allowance.

## For the person to decide

Add the reader on this computer? OCR was put off before. **Recommended: yes.** Without it, scans can't be searched or marked, and a model that can't see gets nothing from a picture.
