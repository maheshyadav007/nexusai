# Theme research: palettes, colour roles and the UX rules behind them

Status: **parked 2026-11-30**, to be taken up later. Nothing here is built except the joined chat sheet (see the end). The person's priority for now is UX for the general public; colour-blind safety and extra accessibility rules (APCA, 3:1 state cues, forced colours) are **not** a factor for now. WCAG 4.5:1 for text stays the floor.

## Where everything is

| What | Where | In git? |
|---|---|---|
| Palette themes as real app themes (Mindful 006, 288, 290, 292), Settings › Appearance palette + mode, `/gallery/palettes` | branch `palette-themes`, commit `618e822` (WIP); write-up `docs/design/PALETTE_THEMES.md` on that branch | branch only |
| Palette author's method, read from his public Bluesky and X | `output/palette-research/AUTHOR_METHOD.md`, images in `output/palette-research/sources/` | local only |
| Colour system sheet: every component and state, 4 palettes × light/dark, contrast audit | `output/palette-research/system/build.mjs` → `nexus-colour-system.html` | local only |
| Screen mockups: Today, Matters, Inbox × 288/006 × light/dark | `output/palette-research/system/screens-mockup.html`, `screens/*.png`, `screens-overview.png` | local only |
| Inbox UX mockup with numbered notes | `output/palette-research/system/inbox-10x-mockup.html` | local only |
| Design-language research: 178 sources, 15 top rules | `output/palette-research/reports/NexusAI design language research.md`, notes in `output/palette-research/research_notes/` | local only |

`output/` is kept out of commits on purpose (2026-11-28 instruction). This file holds the decisions so they survive without it.

## Decisions so far

1. **Picks, in order:** Mindful Palettes **288** (linen, clay, sage, forest) first, **006** (ivory, petrol, pink, coral) second; 292 and 290 kept as options.
2. **288 in both modes.** Light on Cream White `#F2EEE2`. Dark on 006's Near Black `#070D0D`, not the author's Young Night grey `#232323`: the person found the grey flat ("no contrast"). The reading sheet in dark sits one small step up (about `#111818`).
3. **Is a palette swap worth it?** Only as a small step. The current paper/terracotta look is already close to 288 light. The value is in the colour *rules* below; the 10x is in UX.

## The palette author's method (Alex Cristache, #MindfulPalettes)

Six colours per palette, light to dark. For each he posts: stacking boards (which colour sits on which), interpolation grids (OKLCH/OKLAB blends), symmetrical APCA ramps (14 steps, equal contrast at the same step across hues), five gradients (canvas → nearest colour … deep → darkest, neighbours only, with grain), and UI buttons.

Rules that repeat:

- No black or white text: text is always another palette colour (dark canvas on light fills, light canvas on deep fills).
- Buttons swap families between modes: deep fills on light (288: Celtic, then Cayenne); light warm fill on dark (288: Rhino Tusk, then Indian Ocean).
- Two accents side by side, one warm and one cool.
- Dark mode is a coloured dark, never inverted grey.

288's swatches: Cream White `#F2EEE2`, Rhino Tusk `#D4A278`, Spicy Cayenne `#9B5B4F`, Indian Ocean `#86B7A1`, Celtic `#2B3F36`, Young Night `#232323`.
006's: Ivory `#F5F1EA`, Soft Pink `#F9A3AA`, Coral `#F5576C`, Petrol `#004953`, Deep Teal `#0F282F`, Near Black `#070D0D`.

## Colour roles for the app (from the sheet)

Every palette fills the same three jobs:

| Role | Meaning | 288 light | 288 dark |
|---|---|---|---|
| Action | primary buttons, focus, unread dot | Celtic `#2B3F36`, cream text | Rhino Tusk `#D4A278`, black text |
| Attention (the red pencil) | **only** "needs you": counts of decisions, due, approval mark | Cayenne fill `#9B5B4F`; text `#8A4D42` | fill `#C97E70`; text lifted to about `#EEA799` (Cayenne fails on black: 3.7:1) |
| Agent | anything the AI is doing | sage text `#3F6F5A` | sage `#92C3AD` |

- Each role has fill, text (≥4.8:1), edge and soft wash, built at fixed contrast steps (equal-contrast ramps). Build shades in OKLCH from contrast targets, not by mixing hexes.
- Status: success from Indian Ocean, warning from Rhino Tusk, danger from Cayenne pushed redder; info derived. Every status shows an icon and a word as well as colour.
- Selection stays an ink tint (house rule) but stronger: hover 0.06, pressed 0.10, selected 0.12 (0.14 dark), plus a 3px ink bar on the selected row.
- Four heights: desk, sheet, card, menu; each with one matching shadow tinted from the desk, and in dark mode higher means lighter.

**Known issue with 006 in dark:** its pink action buttons and coral "needs you" read as the same colour. Fix before offering it: dark action becomes ivory or petrol.

## AI colour: the rule that changes most

Research (NN/g on the sparkle, Shape of AI, Polaris `magic` vs `critical`) says the current rainbow wash behind the brief is generic and dates fast, and that "AI did this" must never share a colour with "you must decide". So:

- The AI gradient uses only the cool family (288: sage → forest, blended `in oklch`), never Cayenne or Tusk.
- It appears only on Posty's postmark and as a thin (about 3px) edge on things Posty made, always with words: "Drafted by Posty", becoming "Edited by you" after an edit.
- Red (the pencil) appears only on what needs a decision. Today it is also on task counts, "Done" buttons and dates; those move to ink.

## The UX rules that matter more than colour (from the research)

1. Actions on each brief line (Draft a reply, Pay, Open), and "Handled for you" with Undo.
2. Undo send (10 s, visible countdown) and Z to undo the last action anywhere.
3. New senders asked once (Screener: Yes / No), bulk mail as bundles cleared with one E.
4. Keyboard triage with Gmail's letters, keys shown on hover; every action in Cmd K with its key.
5. Buttons name the outcome ("Send reply", "Move 9 emails"); only actions that leave the machine ask first.
6. Posty ends with one result: what it did, one question, the reason ("because you…"), sources you can open.
7. Reading sheet: 16px body, about 1.45 line height, about 70 characters wide; earlier messages folded; remote images blocked with one quiet bar; styled HTML mail on its own paper card in dark mode.
8. Speed you can feel: opening mail is instant with no animation; loaders only after 150–300 ms.
9. Three densities (Roomy, Default, Compact) in one control.

## When this is taken up

1. Fix 006 dark's action colour, then rebase `palette-themes` on `main`.
2. Apply 288 with the role table above as the default theme; 006 as the second in Appearance.
3. Change the AI gradient and the red-pencil uses at the same time, since they are the visible win.
4. Then the UX rules, one at a time, each from a mockup the person approves (`screens-mockup.html` is the starting point).

## Built from this so far

**2026-11-30: the chat and the page are one sheet.** With the chat pinned beside the page, the page loses its right corners and gap, the chat its left corners, and a straight line divides them (`app/globals.css` `.sheet-joined`, `data-sheet-joined` in `ui/features/assistant/AssistantDock.tsx`). On a screen narrower than `layout.page` the chat still lies over the page as its own sheet. Test: `e2e/zz-chat.spec.ts`, "the chat sits attached on the right…".
