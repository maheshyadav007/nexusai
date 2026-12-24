# The Documents page

Status, 2026-12-24: **built as the list only**, waiting for review. Mahesh: the smooth motion is fine, "lets have list only no need at top as of now". Checks: `frontend/e2e/core/18-documents.spec.ts` (DC-1 to DC-9). Pictures of the real page: `output/documents-built/`; the drawings before it: `output/documents-redesign-mockup/`.

## As built, where it differs from the plan below

- No pages on top and no cut-outs in search. A result shows the line the words are on; the page beside it and the opened PDF mark them.
- **Rooms' files are left out.** They could only be listed, not opened, searched or asked about, until `READ_FILES_PLAN.md`, step 5.
- The lines an answer came from aren't marked, for the same reason (steps 2 and 3).
- PDFs, scans and pictures show their true pages, drawn by the app (`modules/documents/draw.py`, PDFium) in a process of its own, kept in memory only. Word, Excel and PowerPoint show their text or tables, and beside a line the small picture Office saved in the file when there is one.
- Links and forms inside a PDF don't work in this view; Download, and the reader in chat and search, still have them.
- The app-wide white page on soft grey isn't part of this.

Measured on this Mac, on made-up files:

| What | Time |
|---|---|
| The list, 3,000 files / 20,000 files | 84 ms / 145 ms |
| Search, 3,000 files / 20,000 files | about 0.2 s / about 1.2 s |
| The page with 5,000 files, until its first lines show | about 0.9 s |
| Opening a file and going back, with 200 lines shown / 1,000 / 3,000 | 0.2 and 0.1 s / 0.2 and 0.2 s / 1.0 and 0.4 s |
| First page of a PDF, first time / after that | about 0.15 s / at once |
| First page of a 24-page, 51 MB scan, first time | about 0.8 s, then about 0.5 s when it's opened and each time new pages are drawn |

The list shows 200 lines at a time, up to 5,000; older files are found by searching.

## What was wrong before

- A row never says who sent the file, though `documents.list` returns it. Searching for a person finds nothing (`_search_keys` looks at names and text only).
- Rows are two lines high with a line between each and the full date on every one.
- Three filters side by side (folder, manage folders, source), and "Home folder" shows the app's own folders (scratch, memory, prompts).
- A file opens in a window over the page with five actions, and again on a full page. Its folder is behind Info.
- A folder can be made but never renamed or removed.

## The page

- **Recent**: one line per file under Today, This week, then months; long months fold. The name leads, then where it came from, its type, and when (Mahesh, 2026-12-24).
- **Folders**: the person's folders as the sections, then Made by Posty, then New folder and what's in no folder.
- **Search** on top: name, person or words inside, with the line it was found on. The best matches show that part of the page, marked. Clicking one grows it into the opened page with the line still marked; Back shrinks it. With reduced motion it fades.
- **Pages**: the newest files, up to four, stand as their own first pages at the top of the newest section, with name, source and time beneath. The rest are lines, so nothing shows twice.
- **Indented**: headings at the left edge; names and pages 28 px in, on one line.
- Pointing at a row slides its first page into the empty left margin, covering nothing. No margin (narrow window, Posty beside it), no page. A click opens it in the same place; right-click has Ask Posty, Open its mail, Show only mail (or whichever source the row has), Move to folder, Download, and Remove for files the person added. Clicking the source opens that mail or message.
- **Opened**: From (opens the mail) and Folder (changes it) above the page. Ask Posty sits beside it, and the lines an answer came from are marked (`READ_FILES_PLAN.md`, steps 2 and 3).

## Where a file came from

One icon and a name: mail and its sender, Uploaded, a room and who shared it, or Posty. In a narrow window the type goes first, then the source keeps only its icon. A long name is cut in the middle, so "v3" stays readable.

| Source | Today |
|---|---|
| Mail | Known for every file, old ones too: it comes from the message itself (`message_parts`). Files the person sent are there as well, under their own name |
| Uploaded | Known for every file (`documents`). A file attached in a chat is saved the same way, so it says Uploaded too; telling them apart would only work for new files |
| Posty | Files in Home's `artifacts`. One the person puts there by hand also counts as Posty's |
| Messages | **New.** Rooms' files aren't in Documents. Each message already keeps its file's name, type, size, sender and room, so old ones can be listed. The file itself isn't fetched, so opening, asking and searching inside need `READ_FILES_PLAN.md`, step 5 |

## New work

| What | Size |
|---|---|
| Files from rooms, listed; opening them needs `READ_FILES_PLAN.md`, step 5 | Medium |
| Search by person, and the line a word was found on | Small |
| Rename and remove a folder (files stay) | Small |
| First pages on top and beside a row, drawn by the app | Medium; shares the page drawing in `READ_FILES_PLAN.md` |
| Marked cut-outs in search | Medium; needs word positions, `READ_FILES_PLAN.md`, step 3 |
| A page growing into the opened file | Small, once pages are drawn |
| More than the 200 newest files on the page (`ListDocuments.limit`) | Small |
| White page on soft grey, for the whole app | Theme change; the Routines branch doesn't have it at `054c1f29` |

## What the pages cost

- A first page is drawn once, when it's first needed, and kept as a small picture. Opening Documents needs at most four and pointing at a row needs one, however many files there are.
- Measured on this Mac with its own `sips`: about 0.06 s and 40 KB for one simple one-page PDF at 330 px wide. A scan or a heavy drawing will take longer; not measured, nor is the app's own drawing.
- Search cut-outs draw at most three pages, after the results are listed, so the list never waits for them.
- PDFs and pictures show the true page. Word and Excel show their text or table as the app reads it, not the exact layout. PowerPoint often carries a saved first slide; not checked.
- A file from a room has no page until the file itself is fetched, so it stays a line.

## Other ideas tried

- A list on the left and one large page on the right that follows the pointer: the real alternative, but it takes half the width and cramps the rows.
- Dates hanging in a left column, and fanned or stacked pages: dropped as clever or decorative.

Tags and the Home folder view leave this page. Nothing is deleted: tags stay saved, and the files stay in Home.
