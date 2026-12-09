# Folders and rules, round 2: one dialog, real rules, right mail in the right folder

Status, 2026-12-09: **Step 1 built and checked** (branch `folders-rules-step1`, merged): B1–B7 fixed with tests, plus "File older mail here" keeping multi-line rules, merged folders being rule-filled when needed, and rule-only folders shown on their mail's side; a move into a new name makes a real folder (Read side) instead of refusing. Checked on the test instance (company mailbox). Steps 2–5 not built. Decisions A and B taken 2026-12-09 as recommended (§5). Simplified the same day: one way in (the sidebar), and what exists must work 100% before anything new is added. Follows `docs/FOLDERS_PLAN.md` (the folder tree, built 2026-11-23). Build when the person says go.

> **The idea.** First make what exists work 100%: mail goes to its folder, every folder shows its mail, mentions are right. Then making a folder and the rule that fills it happens in one place, the sidebar right-click ("New folder…"). It shows how much mail matches and moves before you commit, and the mail really moves. Settings stops repeating it. Posty can do everything the dialog can. Small steps, each checked on the real mailbox before the next.

---

## 0. Picking this up

- Read this file, then `docs/FOLDERS_PLAN.md` §4 and §6 (the model and code facts).
- Mockups, approved: `output/folders-review-mockup/v13-final.png` (a new folder in each home). Path 1 of `v11-final.png` shows the sidebar menu. Path 2 there (email right-click) is **dropped**.
- Memory rules that apply: mockup before UI, mail is the product (check on the real mailbox), never delete on Google's server, every bug fix adds a test, update `CHANGELOG.md` and the guide pages.

## 1. Decisions taken (2026-12-09)

1. **One dialog, one way in: the sidebar.** Right-click a home or folder → New folder…; Inside = what was right-clicked, the cursor starts in the subject value. Edit folder opens the same dialog. No right-click on mail cards.
   - **Home right-click menu, exactly as drawn (v11 path 1):** New folder… · Sort senders…. Nothing else: "Mark all read" leaves the home menu. The home's hover menu (folder list) loses "Manage", whose page goes away (§1.11).
   - **Folder right-click menu:** Mark all read · New folder inside… · Edit folder… · Hide from sidebar · Remove folder…. New folder inside… and Edit folder… open the one dialog.
   - **Dropped, because they repeat the dialog:** "File older mail here…" (the dialog's Move existing mail / Sort existing mail does it) and "Show in Priority" (a dialog option). The dropped "File older mail here…" also used only the old single sender/subject (`module.py:3175`), not the full rule.
   - **Each option has one home.** Folder settings (name, inside, rule, move existing, Show in Priority) live only in the dialog. Actions on the folder (mark read, hide, remove) live only in the menu. Nothing is in both places, and nothing is in Settings.
2. **The name is unique.** Case doesn't matter. The field's top border shows **Available** (green) or **Exists** (red). Nothing else goes on borders, and nothing that's already shown elsewhere is repeated.
3. **Rule shape (Outlook/Gmail).**
   - A line is a field plus values. The values on one line are OR.
   - Lines are AND. "+ Unless" lines are exceptions; any one that matches stops the rule.
4. **Subject first.**
   - The field picker order: Subject starts with › Subject has › Subject words › From › To › Attachment › More (today's fields only).
   - When two rules both match an email, the same order decides which wins (see §5, open decision A).
5. **Room for 3 rule lines** is reserved, so adding a line doesn't move anything below it. A fourth line scrolls inside that area.
6. **Filed by: Rule | Posty.**
   - In Read by Posty either can be chosen. Posty mode is a description box of the same height. It has no count, and its "Sort existing mail" option is off by default, since it uses the plan.
   - In Kept private it's always Rule: Posty is greyed out.
7. **Match line:** "N match · N to move · N mention you" with **View**.
   - View opens a popup with tabs To move / Already here / Names you.
   - Emails are never listed inline.
   - "Mention you" is only shown in Kept private.
8. **Options:**
   - Move existing mail: on by default.
   - Show in Priority: on by default in Read by Posty, off in Kept private.
   - There is no mentions checkbox. Mentions always reach Posty.
9. **What counts as a mention in email.** An email in a folder Posty doesn't read reaches Posty when both hold:
   1. **The email is a reply or forward.** Its own Re:/Fwd: prefix or In-Reply-To header decides it, not the thread size, because threads are guessed.
   2. **The sender's own new words name you.** Quoted earlier mail and signatures don't count. Names come from This is you, matched as today: whole words, a single name followed by another surname is someone else, and the Not you list is ignored.

   Removed:
   - The "a person wrote it" check (`_builtin` in `person_replying`).
   - The "mentioned you" subject exception (`mentions.TOLD` / `told`).

   Accepted: GitHub or Jira comment mail sent as a reply that names you will reach Posty.
10. **Chat mentions (Knox) are separate and later.** First look at what Knox really sends (the text, and the mention ids) on the company machine, then decide. Not part of this plan.
11. **Settings stops duplicating.**
    - The Your folders page goes away; its row actions are already on the folder right-click menu.
    - Settings › Rules keeps only rules that don't file into a folder.
    - "Category: X" rules are edited through the folder.

## 2. Bugs to fix first (each with a test)

| # | Bug | Root cause | Fix |
|---|---|---|---|
| B1 | Kept private folder pages are always empty, though the count shows mail | `app/(app)/mail/category/[name]/layout.tsx` passes `folder="inbox"`, so the list uses the `reads` filter | Pass the folder's real side (`kept` when `ai_reads` is off) |
| B2 | Mail filed by a new rule stays where it was | `rules.save` writes the file but never refiles existing mail | Saving a rule with "Move existing mail" refiles through `_apply_category_rule(refile=True)` |
| B3 | A rule naming a new folder creates no real folder; it appears on the Read side | `category_rows` adds unknown names with `ai_reads` on | A rule's folder is created through the folder door (`save_category`), on the chosen side |
| B4 | Duplicate names that differ only in case | `set_category` and rule saves skip `folders.check_name` | Check on every door: rules, `set_category`, Posty tools |
| B5 | Editing a sender in Settings › Your folders replaces a multi-condition rule and doesn't refile | `update_category` rewrites the conditions with `refile=False` | Goes away with the page (§1.11). Until then, edit the matching line only and refile |
| B6 | Merging into a new name creates it on the Read side (kept mail exposed); rules keep the old name | `merge_categories` INSERTs with `ai_reads=1`, no `_follow_side`, no rule rename | Create on the source's side, follow the side, rename "Category: Old" |
| B7 | Mentions too loose | `told()` and the tool check (§1.9) | Remove both. Tests: a tool reply naming you counts; "Dear Mahesh" in a first email doesn't; quoted names don't |

## 3. Build steps

**Step 1: bugs B1–B7, mentions first** (backend, plus one line in the frontend for B1). No UI change. Then check on the real mailbox (:4000) that every folder shows its mail, rule-filed mail has moved, and hidden replies that name the person reach Posty while first emails don't. Don't start Step 2 until this holds.

**Step 2: rule engine** (`contracts/mail.py`, `modules/mail/rules.py`)
- `RuleCondition` gets `values: list[str]` (OR). An old single `value` is read as one value; no rules file migration is needed.
- Winning order in `for_folders`: by condition kind (§1.4), then folder position, then file order.
- `categories.preview` returns match, to-move and named counts plus examples for each tab. `RulePreview.named` already exists.
- Contract first, then `npm run contracts`.

**Step 3: the dialog** (`ui/shell/NewFolder.tsx` becomes the one dialog; primitives only; text in `en.json`)
- The parts drawn in v11/v13: name with a border status, Inside, Filed by, rule lines with value chips, + And / + Unless, the match line, the View popup, options.
- Entry: the sidebar and home menus only (`MailNavMenu`, `HomeNav`).
- Edit folder opens the same dialog, filled in.
- Remove Settings › Your folders and filter Settings › Rules (§1.11).

**Step 4: Posty parity** (`modules/agent/work_tools.py`)
- `create_mail_folders` takes `inside` (side and parent), `conditions` (lines with values, unless), `move_existing`.
- A preview tool returns the same counts, so Posty can say "240 match, 240 to move" before acting.
- `save_rule` goes through the same folder door, so it gets the name check and refiling.
- Moving a folder between homes is allowed.
- Tests with the fake model.

**Step 5: ship**
- `make check`.
- Try it on the real mailbox on :4000: a kept folder by subject, a Read folder by Posty, a rule from an email.
- Never delete on Gmail.
- `CHANGELOG.md`, guide pages, update this file's status.

## 4. Out of scope

- Right-click "Create rule…" on an email (dropped 2026-12-09 to keep it simple).
- New condition kinds (Me on To/Cc, only me, subject or body, size, importance): later, once the existing ones are proven. The picker shows only today's fields, subject first.
- Knox/chat mentions (§1.10).
- Gmail's "Also apply to matching conversations" beyond Move existing mail.
- Rule actions other than filing (mark read, notify, tag stay where they are in Settings › Rules).

## 5. Decisions A and B (taken 2026-12-09, as recommended)

- **A. Which rule wins** when a subject rule filing into a folder Posty reads and a sender rule hiding mail both match. Recommended: **hiding wins**, so nothing private leaks to Posty. Otherwise the subject-first order decides.
- **B. First name alone** in email: it counts today. Recommended: keep it on for email.
