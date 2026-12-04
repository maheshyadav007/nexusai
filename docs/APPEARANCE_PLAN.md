# Appearance upgrade: the working task list

Agreed with the person on 2026-12-04 and 2026-12-05, from mockups built on the real app with real data. Mockups (kept out of git, like all of `output/`): `output/home-mockups/` (Today, chat states, icons) and `output/page-mockups/` (other pages, Settings, Back office). Branch: `appearance-pastel`. The three bugs raised alongside are TODO items 50–52 on branch `fixes-2026-12-05`.

Tick a task only when it's built, tested, and checked on a screenshot of the real app in light and dark.

## Rules every task follows

- **Nothing hard-coded.** Colours, fonts, sizes, motion and the icon set come only from the theme files (`frontend/ui/theme/themes/*.json`, `font-catalog.ts`, `ui/icons`). `npm run check` (with `check:hardcode`) passes after every task.
- **One look.** Grey-brown ground, pitch-black text, one pastel only on the next thing to press, red only for what's late or urgent. One serif title per screen. No gradients, glows, sparkles, chat bubbles, robot or eyeglass icons, or pills around counts.
- **One page template** (phase 3) for every page; no page invents its own layout.
- **Mockup first** for anything not already approved below.

## Decisions (all approved 2026-12-05: postmark, notebook, dried rose, the names)

- [x] **Settings layout:** B (a soft panel per group) by default; C (group name on the left) built from the same template and switched by one theme value, to try.
- [x] **Read by Posty icon:** A tray, B Posty's postmark (recommended), C open envelope. `home-mockups/L1-read-private.png`.
- [x] **Memory icon:** notebook (recommended), notepad, bookmarks, brain or light bulb. `page-mockups/6-memory-icon.png`.
- [x] **Default pastel:** dried rose (in the mockups), cocoa milk or mauve. `home-mockups/pastels/all.png`.
- [x] **Names:** "Back office" for the internals area; "Read by Posty" and "Kept private" for Read by AI and Hidden from AI; "Agents" for Agent channel.

## Phase 0: land the three fixes (branch `fixes-2026-12-05`)

- [x] 50. A file link in a chat answer opens in NexusAI's reader; quick ask opens app pages in the main window and web links in the browser.
- [x] 51. Download checks for a newer version first; Check again sits beside Download.
- [x] 52. Quick ask no longer crashes on a routine waiting for a yes; the box has an error boundary with Try again.
- [ ] Commit, open the pull request, merge to `main`, then rebase `appearance-pastel` on it.
- [ ] Try all three in the Windows desktop app (quick ask and updates run only there).

## Phase 1: foundation in the theme

- [x] Accent split into text (`default`) and fill (`fill`, `fillHover`, `fillOn`); buttons use the fill (WIP on `appearance-pastel`, not committed).
- [x] `state.selectedWith`: a theme can wash selected rows with the ink or the fill.
- [x] Pastel Light and Pastel Dark themes; Instrument Sans as a font choice ("One family").
- [x] Final colours from the approved look: desk `#E7E4E0`, page `#F8F7F5`, raised `#FFFEFD`, ink `#000`, second `#4F4A45`, quiet `#6E6863`, red `#A33328`; dark versions to match.
- [x] Pastels as an open-ended list in the theme file (not four fixed names), each with fill, hover, text-on and a dark version. Settings lists whatever the file holds.
- [x] Instrument Serif for the one title per screen; Instrument Sans for everything else. Both in `font-catalog.ts` and loaded in `fonts.ts`.
- [ ] Sidebar selection: a light raised row and a filled icon, never the pastel.
- [x] AI colours (`color.ai.*`) quiet enough that no rainbow rim remains; remove the `ai-glow` look from buttons and the brief.
- [x] Icon set: add Phosphor under `ui/icons/sets`, regular and fill weights, and switch `ui/icons/index.tsx` to it. Only icons that say what a row is.
- [x] Motion tokens: one easing, 160 ms feedback, 320 ms movement, 560 ms tip roll; all off with reduced motion.

## Phase 2: the shell

- [ ] Sidebar groups: Today, Matters, Documents · Mail (Priority, Read by Posty, Kept private, Starred, Sent, Drafts) · Posty (Sessions, Memory) · Planner (Tasks, Reminders, Routines) · Integrations at the bottom.
- [ ] Agents and Activity leave the sidebar (they go to Back office, phase 8).
- [ ] Folders behind a menu that opens on hover (and the right arrow key) for Read by Posty and Kept private, with New folder and Manage folders; the sidebar never grows.
- [ ] Account menu opening upwards from the name: Settings (⌘ ,), Back office, Help and guide, About and updates (with the version), Dark mode switch. No Sign out.
- [ ] Top bar: the island only says what Posty is doing (upright text, sized to it); Approvals as a word with its count in red; bell with a red dot. "Since you last looked" moves into notifications.
- [ ] Page meets the window's right and bottom edges; only its top-left corner is rounded.

## Phase 3: shared page parts (in `ui/primitives`, used by every page)

- [ ] Page header: serif title, one line under it, the main action as a pastel button on the right.
- [ ] Toolbar: search on the left, one filter switcher on the right, at most one quiet extra.
- [ ] Group label with a count.
- [ ] One row: optional icon or initial, title, grey second line, details or controls on the right; lifts on hover; actions appear on hover.
- [ ] List with detail beside it, split by one line.
- [ ] Select with its menu (tick on the current choice), segmented switch, toggle (black when on).
- [ ] The same centred column width on every page.

## Phase 4: Today

- [ ] Date, the serif greeting, and the envelope with the pastel stamp and Posty's postmark. Flat page, no gradient.
- [ ] "Today's brief" with when it was written and its sources; the brief as rows: the most important one first in red, the due time on the right, actions on hover (Draft reply, Open bill, Decide, Open).
- [ ] No tabs, counts or switcher on Today (Matters has them).

## Phase 5: the chat in its three states

- [x] Right panel (the usual state): steps back (its own tint, quiet header, no divider); no starter headline or suggestion list; one chat box with the model picker; send button in the pastel.
- [x] Minimised: a slim bar at the bottom of the page ("Ask Posty about your mail", new answers), not a pill in the corner.
- [x] Full page: same header and box; Sessions selected in the sidebar.
- [x] Tip line above the chat box in every state: rolls up to the next tip, pauses on hover, shows which tip; "Try asking …" suggestions are tips you can click. Tips only for features that exist.
- [x] Double-tap Ctrl in the browser tab opens or restores the panel with the cursor in the box (focuses it if already open); Esc minimises. The tip says "while NexusAI is open" in the browser.

## Phase 6: pages on the template

- [x] Documents: drop anywhere on the page plus Add files; filters All, From mail, Uploaded, Home folder; file-type icons.
- [x] Sessions: Agents' chats as one row that opens; filters All, Waiting.
- [x] Memory: groups with no row icons; Source, It's true, Remove on hover.
- [x] Integrations: install folded into Add; connectors with initials, plugins with their icons; one toggle style.
- [x] Tasks, Reminders, Routines: checked against the template and moved onto it.

## Phase 7: Settings

- [x] Sections: General, You, Mail, Privacy, Models, This computer, About and updates; then What's new, greyed with "Soon".
- [x] Search box at the top (opened with "/"): results across sections, each with where it lives.
- [x] Rows: name, a short grey line, the control on the right; no line under every row (layout B by default; C by setting template.groups to "aside" in a theme file).
- [x] General: theme, pastel (from the theme file, with previews), font (from the font catalog), island words, notifications, Ask Posty shortcut, keyboard shortcuts.
- [x] About and updates: the about text, version, team; update state with Check for updates (and Check again while one waits); "What's new: soon".
- [x] Internals move out to Back office: Your agents, the Mail agent, Conversation memory, Search by meaning, Model use, Resource use, Developer options.

## Phase 8: Back office

- [x] Opened from the account menu; Settings' layout and template.
- [x] Sections: Agents (list with detail), Activity, Logs, Usage (Model use, Resource use), How Posty thinks (Conversation memory, Search by meaning), For developers (Developer options).
- [x] Old routes (`/agent/channel`, `/agent/activity`, `/logs`, Settings sections) redirect to their new place.

## Phase 9: Help and guide

- [x] The NexusAI guide (TODO 14) on the template: search, topics as rows, "Ask Posty about this".
- [x] What's new (TODO 20) stays a placeholder until the person asks for it; when it comes, it reads `CHANGELOG.md`.

## Phase 10: motion and finish

- [ ] Motion pass: chat panel open, minimise and full page; page changes; lists updating; counts changing; tab highlight sliding; island changing.
- [ ] Dark theme pass on every screen above.
- [ ] e2e tests updated for the new names and places; `npm run check` and the browser suite pass.
- [ ] Screenshots of every page in light and dark, reviewed with the person.
- [ ] `CHANGELOG.md` entry; TODO items closed.
