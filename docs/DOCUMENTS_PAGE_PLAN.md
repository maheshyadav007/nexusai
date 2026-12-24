# The Documents page, redrawn

Status, 2026-12-24: **proposed, nothing built.** Pictures: `output/documents-redesign-mockup/` (`node draw.cjs` redraws them on a running throwaway copy). Same look as the new Routines page.

## What's wrong today

- A row never says who sent the file, though `documents.list` returns it. Searching for a person finds nothing (`_search_keys` looks at names and text only).
- Rows are two lines high with a line between each and the full date on every one.
- Three filters side by side (folder, manage folders, source), and "Home folder" shows the app's own folders (scratch, memory, prompts).
- A file opens in a window over the page with five actions, and again on a full page. Its folder is behind Info.
- A folder can be made but never renamed or removed.

## The page

- **Recent**: one line per file under Today, This week, then months; long months fold. Kind, name, who it's from, when.
- **Folders**: the person's folders as the sections, then Made by Posty, then New folder and what's in no folder.
- **Search** on top: name, person or words inside, with the line it was found on.
- Pointing at a row shows its first page, folder and size. A click opens it in the same place; right-click has Ask Posty, Open its mail, Move to folder, Download, and Remove for files the person added.
- **Opened**: From (opens the mail) and Folder (changes it) above the page. Ask Posty sits beside it, and the lines an answer came from are marked (`READ_FILES_PLAN.md`, steps 2 and 3).

## New work

| What | Size |
|---|---|
| Search by person, and the line a word was found on | Small |
| Rename and remove a folder (files stay) | Small |
| First page on hover, and pages drawn by the app | Medium; shares the page drawing in `READ_FILES_PLAN.md` |
| More than the 200 newest files on the page (`ListDocuments.limit`) | Small |
| White page on soft grey, for the whole app | Theme change; the Routines branch doesn't have it at `054c1f29` |

Tags and the Home folder view leave this page. Nothing is deleted: tags stay saved, and the files stay in Home.
