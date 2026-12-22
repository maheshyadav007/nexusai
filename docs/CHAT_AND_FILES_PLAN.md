# Posty chat, and finding what Posty makes

Status, 2026-12-22: **steps 1 and 2 built.** Category 5 on the planning board (`TODO.md`). The approved mockup is `output/chat-header-mockup/v1.png`; the real screens are beside it (`real-*.png`). Deleting is in `modules/agent/delete_chat.py`, which says table by table what goes and what stays.

**Goal:** it's clear who you're talking to, chats are easy to keep or throw away, and what Posty makes is one click away.

**Left out by the person (2026-12-22):** better chat titles; moving the model choice out of the message box (PC-10); Why on emails and brief lines, the Priority reason and end date, and an editable `## Output` (IL-3, IL-8, IL-24).

---

## Step 1. Finding what Posty makes (no look change)

**Files are links (item 64).** The chat already opens a link to a file under Home in the reader (`chatUrl` in `links.ts`), but the tools only say "Wrote 812 characters to /path".
- Tools that make a file return its link, ready to copy into the answer, and `system.md` says to link files made.
- Done when: on the fake model, a file made is linked in the answer, and the link opens it.

**No empty chat folders (item 58).** Titles are shown already; empty folders still are too.
- Home › scratch leaves out folders with no files in them.
- Done when: a chat with no files isn't listed, one with a note is, under its title.

**No bare ids (item 3).** "Read conversation 225", "Read document m:12:2", "Change tasks 3, 4".
- One backend helper names things by title, using the lookup citations use (`sources.describe`), for approval cards, Activity and the trace's chips. No title found: the action alone ("Read a conversation").
- Done when: a test over every tool's summary and chip finds no raw id.

## Step 2. The chat (mockup)

**Posty at the top (PC-11).** Mascot and name before the chat's title, in the panel and on the full page. Another agent's chat shows that agent. The title still opens the chat list.

**Pin, rename, delete (PC-8).** ⋯ on a chat's row on hover, in the chat list; the same menu by right-click on the Sessions page.
- **Pin:** a Pinned group on top, in both lists. New answers and chats waiting on them stay above it.
- **Rename:** the command exists; this gives it a place.
- **Delete** asks once, then removes the chat's messages, its queue and permissions, its waiting questions, its unread mark, its folder in scratch, and later its wake-ups (`WAKEUPS_AND_TODOS_PLAN.md`). It stops a run first.
- **Stays:** tasks, reminders, memory, documents, usage totals and the Activity log, without a link to the chat. A memory's quote stays, so it can still say why.
- Not offered for an agent's own chat, a room's, or a routine's.
- **Delete takes Archive's place** in the menu. Chats archived before stay as they are.
- Done when: a pinned chat is on top after a restart; a deleted one is gone from both lists, search and scratch, while a task made in it is still there; deleting a running chat stops it; an agent's own chat has no Delete.

## Separate

- **Word and HTML in the reader (item 55):** a bigger job of its own; to plan.
- **Dropped:** item 67 (the header is icons on one row now). Item 66: a permission changed mid-chat already applies to the next call (`tools.py`, read per call), so only the line saying so was left.
- **To check:** the difference view of IL-4, listed as missing though a commit says it's built (`f9fcbe75`).
