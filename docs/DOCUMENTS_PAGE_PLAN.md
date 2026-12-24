# The Documents page, redrawn

Status, 2026-12-24: **proposed, nothing built.** Pictures: `output/documents-redesign-mockup/` (`node draw.cjs` redraws them on a running throwaway copy). Same look as the new Routines page.

## What's wrong today

- A row never says who sent the file, though `documents.list` returns it. Searching for a person finds nothing (`_search_keys` looks at names and text only).
- Rows are two lines high with a line between each and the full date on every one.
- Three filters side by side (folder, manage folders, source), and "Home folder" shows the app's own folders (scratch, memory, prompts).
- A file opens in a window over the page with five actions, and again on a full page. Its folder is behind Info.
- A folder can be made but never renamed or removed.

## The page

- **Recent**: one line per file under Today, This week, then months; long months fold. The name leads, then where it came from, its type, and when (Mahesh, 2026-12-24).
- **Folders**: the person's folders as the sections, then Made by Posty, then New folder and what's in no folder.
- **Search** on top: name, person or words inside, with the line it was found on.
- Resting on a row shows its first page, folder and size. A click opens it in the same place; right-click has Ask Posty, Open its mail, Show only mail (or whichever source the row has), Move to folder, Download, and Remove for files the person added. Clicking the source opens that mail or message.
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
| First page on hover, and pages drawn by the app | Medium; shares the page drawing in `READ_FILES_PLAN.md` |
| More than the 200 newest files on the page (`ListDocuments.limit`) | Small |
| White page on soft grey, for the whole app | Theme change; the Routines branch doesn't have it at `054c1f29` |

Tags and the Home folder view leave this page. Nothing is deleted: tags stay saved, and the files stay in Home.
