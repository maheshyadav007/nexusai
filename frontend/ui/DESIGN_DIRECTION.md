# NexusAI Design Direction

Status: **approved 2026-11-01** (step 0.5 in `docs/COMPONENT_PLAN.md`). Every screen follows it.

Produced with [unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky ([@heydamir](https://x.com/heydamir)), CC BY 4.0, reviewed at commit `1d13095`.

## Direction

- **Product:** A local agent that reads a corporate employee's mail, files and notes and handles the routine work, with every action visible, approvable and undoable.
- **Character:** Steady, candid, a little warm.
- **World:** A well-kept desk: paper, ink and a red pencil that marks only what needs your decision.
- **Moments:** The Focus feed, showing work being handled live, and the approval card, where a draft waits for your decision.
- **Signature:** The four-segment stage bar from v9, used wherever agent work appears: feed, live pill and session list.

## Mode: polish v9, with one larger change

v9 already has character, so it keeps its identity. Only the audit findings change, plus the surface color.

**Keep:** the terracotta accent, the three-pane layout, the live pill, the Focus feed, the stage bars, the serif page headline and the plain voice ("What should I take off your plate?").

## Audit of v9

Measured on the rendered home screen, except where the source file is named.

| Area | Finding | Fix |
|---|---|---|
| Layout | The root has `min-width:1500px`, so at 1366px and 1440px the agent panel is cut off, including the Send button | Fluid layout that works from 1366px, as the quality bar requires |
| Layout | Titles truncate to "New mail from ...", "Active pull ..." and "Swarm r..." | Give titles room; move meta out of their way |
| Type | 53% of text (130 of 244 elements) is below 11px, down to 8.5px | Enforce the theme's 11px minimum |
| Type | 18 font sizes on one screen | The six sizes already in the theme |
| Type | Instrument Serif's "1" reads as "l", so "41" looks like "4l" | Numbers always use the sans or mono face |
| Type | 16 uppercase tracked labels, such as `MAIL` and `DOCUMENTS` | Sentence case |
| Color | Meta text is 3.24:1 and faint text 2.26:1 on the page, against a 4.5:1 target | Theme `ink.muted` for all meta text (5.26:1 on warm paper) |
| Color | Peach surfaces, three colored radial washes and a dot grid behind everything | Quiet surfaces, no washes |
| Color | Accent on every toggle, dot, count and status, so nothing stands out | Accent marks only what needs a decision or is running |
| Color | Connector tiles in three colors | One neutral tile style |
| Effects | 14 gradient elements on screen | Solid surfaces; a tonal step at most |
| Icons | `✦` marks every AI insight; `⚙ 👍 👎` appear in the source | Line icons from one set |
| Spacing | 67 different padding values in the source, such as `11px 13px` | Theme space steps only |
| Motion | Six continuous animations at once: aurora, breathe, spin, equalizer, sweep and pulse | Only real running work may move, and it respects reduced motion |
| Motion | 43 uses of `transition:all` in the source | Name the properties |
| Copy | "41 handled" appears at least five times | State it once |
| Copy | Developer terms: "urgency 0.91", "re-embedded", "386 chunks" | Say what happened and why it matters to the reader |
| Content | Demo data suits a software engineer (GitHub, Linear, pull requests) | Gallery data about mail, documents and meetings |
| Navigation | Live pill, view tabs and page title stack in the header | One clear level per job |

## Theme changes

Applied to `nexus-light`. `nexus-dark` follows the same rules, with its peach tints removed. Values go in theme files only.

| Token | v9 | Now |
|---|---|---|
| `color.surface.page` | `#F8EAE2` | `#F7F4EE` |
| `color.surface.raised` | `#FCF3EE` | `#FDFBF7` |
| `color.surface.sunken` | `#F6E7DE` | `#EFE9DF` |
| `color.line.subtle` | `#E9CDBF` | `#E5E2DD` (`ink.primary` at 8% on the page, as a solid color) |
| Accent, ink and status colors | Current values | No change; accent on the new page is 5.45:1 |
| `type.family.sans` | `space-grotesk` | `instrument-sans` |

## Decisions

1. **Surfaces:** warm paper, not v9's peach.
2. **Interface font:** Instrument Sans for now. Fonts must stay easy to swap, so each theme chooses its own; see "Fonts" in section 2 of `docs/COMPONENT_PLAN.md`.
3. **The chat runs the app (2026-11-01).** One conversation view is used by a dock that minimizes to a pill, the session page and setup. Agents talk to the person on Today, and to each other in the Agent channel. Anything waiting on the person shows the same count in the sidebar, the pill and Today.
4. **Chat rendering:** the person's messages sit in a tonal bubble with copy, edit and time on hover. Replies are plain text on the page with copy and time. Work folds behind one thinking line, and next steps are rows. Decisions get cards. Their shapes come from Beautiful UI and AICSS's free components, on our tokens.
5. **Motion:** every movement goes through `ui/primitives/Motion.tsx`, with the theme's durations and easing. Screens say what's happening (`Rise`, `Reveal`, `Swap`, `CountPop`, `ActiveMark`, `Steps`), not how it moves. People who ask for reduced motion get none, including fades. A loop is allowed only for work really running. The patterns follow transitions.dev (origin-aware menus, number pop-in, text swap, modal scale, panel reveal), rebuilt on our tokens. Nothing is copied from it.
6. **One door (2026-11-02).** Screens only use `ui/primitives`. They never import Motion, Radix or lucide directly and never write a raw `<button>`, `<input>`, `<textarea>` or `<select>`; `npm run check:hardcode` fails if they do. So replacing a component, or changing how every button presses, means editing one file. Icons work the same way: each icon set lives in `ui/icons/sets`, and one line in `ui/icons/index.tsx` picks which one the app draws with.


## Letter on the desk (2026-11-28)

Approved on the components canvas (https://claude.ai/artifact/KpPadJtAKnPN258E1gMNnG): calm, rounded, friendly, with character, because the app is mostly reading. It replaces the flat paper of 2026-11-01. All values live in the theme files; screens get them only through primitives.

- **One sheet on a desk.** The sidebar and top bar sit on the desk (`surface.desk`); the page is one rounded sheet (`.sheet`: `surface.page`, lit from above through `surface.lit` to `surface.shade`, `shadow.sheet`, `radius.sheet`). Inside, cards are tonal areas (`surface.sunken`) without borders, so the sheet is the only real box. The sheet is never white.
- **Grain and pressed words.** A faint paper grain on desk and sheet (`texture.grain`, `texture.blend`). Words on the desk are pressed in (`.press-text`, from `color.press`). Large serif headings use ink that deepens down each line (`.ink-tone`, `ink.tone` to `ink.primary`). Reading text stays plain ink.
- **Selection is ink, never white, never the accent.** A chosen row, tab, segment or setting gets `bg-selected` (ink at `state.selected`); hover gets `bg-hover`. Tiles and swatches show a ring of ink. The accent is for meaning only: state, due, sources, the primary action.
- **Corners nest.** A card's radius minus its padding is the radius of a control inside it: `radius.sm` tags, `radius.md` controls, `radius.lg` cards, `radius.sheet` the sheet. Pills only for what floats alone.
- **Fonts are a choice.** Six pairs in `ui/theme/font-catalog.ts` (`FONT_PAIRS`), picked in Appearance (`font` setting, default `soft`: Fraunces with Figtree). Headings (h1, h2, `.font-serif`) use the pair's serif; everything else its sans. Nothing else names a font.
- **AI keeps its colours.** AI buttons, results and suggestions keep the AI gradient (`color.ai`), so anything the AI does is recognisable at a glance. Today is a letter (2026-12-05, one list with a pen and two days since 2026-12-24, `docs/TODAY_LETTER_PLAN.md`): the greeting in the centre with the red wax seal (`WaxSeal`) at the right, what needs the person in the brief font picked in Appearance (`.font-letter`), a P.S. and the lead agent's signature. It moves only when the person does something: a pen stroke through a finished line (`.pen`), and the level rising in a small repeat (`HabitMark`).
- **Icons:** 1.75 line (`icon.stroke`), in the text's colour.

### Components, defined once

| Need | Use | Rule |
|---|---|---|
| On or off | `Switch` | On is ink |
| One of 2–4 short options | `Segmented` | `preview` above the label when the options are visual |
| One you must see to judge | `TileGroup` | `shape="swatch"` for colours: a dot, no tile |
| One of 5 or more, or long names | `Select` | |
| A time or a day | `TimeField`, `DateField` (`ui/shell/WhenFields.tsx`) | Never the browser's own picker |
| Several | `Checkbox` | Checked is ink |
| Sections of a page | `Tabs` | Words with a line under the current one, never a pill that reads as a switch (2027-01-02) |
| A setting | `SettingRow` inside `Card` | Name on the left, control on the right |
| A part of a page ("Waiting on you") | `Panel` | A tonal area, no border; accent icon only when it needs you |
| A sidebar row | `NAV_ROW` / `navRowState` (`ui/primitives/navRow.ts`) | Every page, folder and home uses it; the hover covers the whole row. A folder holding others is one row: click opens and unfolds, click again folds |
| Search | `SearchBox`, an icon at the right of the sidebar's first row | Opens the centred palette (also Cmd/Ctrl K, with the sidebar put away too) |
| A menu, dropdown or right-click | `Menu`, `ContextMenu` (one file) | Same panel and rows; icons on every line or none (`menuHasIcons`) |

## Steps, not long forms (2026-12-11)

Agreed over the Hide from AI mockups v8–v12 and the New folder mockup v13 (`output/hide-tags-mockup/`). A dialog with several choices is one fixed-size sheet: step names on top (a line slides under the current one; a finished one goes back), the steps slide sideways, the footer stays put with the count and the action, no dividing lines, nothing picked repeated in the header. It opens on what it came from: the right-clicked conversation's tags and senders, or the group or folder New folder was opened from, already selected. Built once as `ui/primitives/StepSheet.tsx`.

## One frame, one header, one edge (2026-12-25)

Agreed with the person on pictures 1 to 13 of the Today and To do round. It replaces "One sheet on a desk" above where the two differ: there is no sheet, corner or shadow around the page any more.

- **The frame.** One bar across the window, `layout.topbar` tall: the app's mark and name alone at the far left; the island centred on the window; problems, mentions, approvals and notices at the right. Under it flat columns (sidebar, page, chat) on one background with thin lines between them.
- **The sidebar's button, Back and Forward** stand together at the left of the row under the bar, with search as one icon at the sidebar's right end (2026-12-26, replacing the full search field and the button on the sidebar's edge). They never move: put away, the page's header has them and its name comes right after. The button is there in both states; pointing at the edge or the app's name still slides the sidebar in, and clicking the name keeps it open.
- **Text sizes (2026-12-28).** At Text size Medium: 13 for rows, chat, buttons and fields; 12 for times, statuses, counts and notes; 14 medium in the sans for a section's heading; 14 for the brief, in regular weight with 600 for its key words; 18 for a page's name and an opened mail's subject; 11 only in the left bar and for tiny marks. Text size moves the text, Density only the space and icons.
- **The header.** Every page starts with `PageHeader` (or `PageBar`): its name, its views right after it (`Segmented`), then search (`HeaderSearch`, an icon until needed), options or filter, and adding last. The sidebar's first row, the page's header and the chat's header share one height, so one line runs across the window. Today alone has none (2026-12-28): its greeting is the page's name, and its column is `max-w-page` with `px-6` beside it, so it fills the window also between the sidebar and the chat.
- **Edges.** A page you read is a centred column of `max-w-reading`. The page's name and each group's title stand on the left edge and the rows under them start a step (24 px, `space.5`) in, with the right edge unchanged (`Section`); the hover fill sticks out and the words don't move. Every page with titled groups does this, Settings included.
- **Arrows lead.** An arrow that says a section or a row opens stands before its name and is always visible, never at the row's end.
- **Sections fold** by clicking their name, with that arrow at one place down the page, say how many they hold when folded, and stay as they were left. Options that only hide things aren't needed then; the options button keeps what folding can't do, such as Show completed.
- **Two list styles, no third** (2026-12-27). Folding sections (`Section` and `Folded`, with the rest behind "more") for Tasks, Routines, Sessions, Agents › Work and, smaller (`compact`), the chat list. A day's name in the middle of a hairline (`DividerTitle`) only for mail, whose column is narrow. Tasks from an earlier day are Overdue, above Today.
- **No three dots.** An element's actions are in its right-click menu, which Shift F10 opens too.
- **What scrolls starts under the header** (`PageBody` in a `page-frame`), so the scrollbar never runs beside the page's name.
- **A mail page's name is its folder list.** It opens every folder of its group with its count (`FolderMenu`); no tabs, nothing behind "more".
- **Lists have no lines.** Mail rows are rounded fills on hover and when chosen, with space between days under a serif heading.
- **What isn't accepted yet has its own view**, drawn like the accepted one with dashed circles.
- **A small thing opens over the page** (a to-do); a thing you read or edit at length opens in the page (a document, a routine).
- **Problems are the frame's**, in the island and behind the icon at the right, never in the page.

## One look for cards in a chat (2026-12-26)

Agreed with the person on two pictures. Every card in a chat is `ui/primitives/ChatCard.tsx`: `surface.card`, a tone darker than the page (lighter in dark), no border, no shadow, one padding and one title size. White (`surface.raised`) is left for what's typed in and pressed.

- **Three types, one look.** Needs an answer (question, permission, message to send, new routine, new task): title, facts, buttons. To read (what was made, found or installed): a link at most. One line (`line`): answered, waiting for its time, done, or running elsewhere.
- **Buttons** (`ChatCardActions`) stand at the left, the main one first, the quiet one last.
- **No boxes in the box.** Options are rows, parts are set apart by space.
- Tables, code and other people's messages in a room take the same tone. Posty's answer in a room has no box, only its name. What was saved or handed over stays a line, errors keep their red tint, and the person's own words their fill. A sent message keeps an empty line under its "via … Posty" line, everywhere (2027-01-02): the line is in the text, so the messenger shows it too.

## Agents' work in a chat (2026-12-26)

Agreed with the person on picture 7 of the agent runs round, after six others. Built in `ui/features/assistant/Work.tsx`.

- **Three shapes, one meaning each** (2026-12-27). An arc is communication between two sessions. A box on the right is what the person typed. A box on the left with its icon inside is a trigger with no session on the other side, such as a wake-up or new mail.
- **A message between sessions** (`SessionMessage.tsx`) is a rounded box with one line of it, and the other session's name on a short, soft, grey arc outside the box: at the bottom left going out, at the top left coming in. A press opens that session, where the message stands whole. No line joins them, and there are no faces or folds.
- **Beside the name** stands whose it is and the latest step while it runs, or the time of what came back. How it ended is told by the reply, never where it was sent.
- **A question uses the question card**, as every question does; the arc over it only says which session it's from.
- **Amber only when it needs the person** ("Vendor lead asks", "Needs your answer").
- **One level at a time.** A lead's own agents show in its chat, never in the chat above. The header says whose chat it is (face, name, work) and its arrow goes up one level.
- **A chat belongs to the agent given the work.** The box says "Message Vendor lead". What it was given comes in, whole in its box. What the chat's own agent writes is plain text, never in a box, in every chat: when it was sent on, the arc under it says where to.

## Things put beside a question (2026-12-26)

Agreed with the person on two pictures. Anything Posty can be asked about (mail, a document, a room, a picture, a web page) is one tile, `ui/primitives/ThingTile.tsx`: `surface.card`, a small sheet, picture or ink nib icon, the name, and who or where it's from.

- **In the box, two across**, above the words. x on hover. What can't be read says so in red in place of the second line.
- **Sent, they stand with the question**, and the box is empty.
- **The same three ways everywhere**: drag it (`ui/shell/things.ts`), right-click › Ask Posty first in the menu, or +. All of them add to the chat that's open. The whole chat takes a drop, and its box shows where with a dashed line.
- **@ isn't for this**, and tasks aren't attached.
- **Ticked rows** (mail, documents) act as one: dragging or right-clicking any of them takes all, and the header becomes `SelectionBar`.

## The same everywhere (2027-01-02)

Agreed with the person over the Settings drawings. Check every new screen against these and the rules above.

- **Alike things look alike.** What is the same kind of thing is an ordinary row of one group with the same control. Mail and Messenger tools get no group or control of their own among the permissions; only their starting value differs. Where one page departs from the others, it is the page that changes.
- **Opening slides.** Every dropdown, menu and row that opens slides open smoothly and in the same way, from one shared motion (`ui/primitives/Motion.tsx`), and not at all for people who ask for reduced motion.
- **A second line earns its place.** Under a row's name stands its state or value, or a few words the name can't carry. No explaining sentences.
- **Settings reads one step larger** than the rest of the app: 14 for rows and 13 for their second line at Text size Medium, following Text size. A page's name stays 18 and a section's heading 14 medium.
