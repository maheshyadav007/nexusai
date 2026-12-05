# Today's brief as a letter (2026-12-05)

Approved mockup: `output/snapshots/today-letter.html` (screenshots in `output/brief-letter-mockup/`).

## Why

The brief read as a to-do list: a "Most important" row set apart, a "Still open" heading, dots and row
lines. The person wants it to read like a letter Posty wrote, keep every matter action, and make the
feedback and freshness easy to see.

## What changes

- **One list, no special cases.** The lead line, New and Still open become one ordered list, in that
  order. No "Most important" label and no section headings. A line's "updated 10:33" / "added …" note
  and the done/dismissed Undo stay as they are.
- **Looks like a letter.** The list sits on a sheet of paper: the theme's `stamp.paper` colour with a
  fine neutral grain (strength from the theme), the theme's radius and raised shadow. No ruled lines,
  no "Dear …". Lines are numbered in red italic lower-roman (i., ii., iii.) in the margin. Done since
  yesterday becomes a P.S. line ("P.S. 2 things got done since yesterday. See them") that opens the
  same list as before; a clear gap above it. Signed "— Posty" (the lead agent's name) in an italic serif.
- **Still a matter.** Right-click and ⋯ give the matter's own menu; clicking a line opens its matter;
  links inside a line keep their own clicks. Unchanged from today.
- **Brief font.** A new setting `letter_font`, offered in Settings › Appearance as a dropdown under
  Font, each option drawn in its own font: Playpen (default), Kalam, Book serif (Newsreader), Shantell,
  Merienda, Cormorant italic, Fraunces soft italic. Fonts load through `next/font` like the others
  (bundled at build, no runtime download). Courgette was considered and dropped.
- **Wax seal.** The envelope keeps its place; the "P" stamp and grey postmark on it are replaced by a red
  wax seal pressed with "POSTY · BRIEF", the day and time of the latest update (`prep_updated` or
  `prep_at`), and "UPDATED". Its colours are new theme tokens (`seal.*`) in both themes, so it follows
  light and dark. `Postmark` stays for the other places that use it.
- **Feedback you can see.** A bordered box: "Was this brief useful?" with Yes, Not really and "Tell
  Posty what to change" as labelled buttons. Not really opens the note box, as today.
- **Footer.** "Covers mail up to 10:33 · 4 overdue tasks · 8 sources". The overdue part links to Tasks
  and shows only when tasks are overdue; "Open session" goes. The line under the brief keeps tasks due
  today and the next reminder, so overdue isn't said twice.

## Approaches

1. Restyle the existing brief component in place, with a theme role for the letter font (chosen).
2. A new `Letter` primitive that any agent-written page could use. More reuse, but there is one user
   today; it can be lifted out later.
3. Have the backend write the brief as one list. Not needed: the sections stay useful to the backend
   (the app keeps them in step during the day); only the look changes.

## Not changing

The brief's content, its backend sections, the matter menu, Undo, freshness notes, the chat panel.

## Left to the builder

Exact sizes from the theme scale; how the P.S. count is worded for 1 vs many; test updates.
