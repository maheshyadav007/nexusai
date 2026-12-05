# Today's brief as a letter: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Today's brief drawn as one numbered letter on theme paper, with a wax seal, a brief-font setting, visible feedback and a footer that links overdue tasks.

**Architecture:** Backend gains one setting (`letter_font`). The theme gains a `letter` font role (set from `data-letter-font` on `<html>`), `seal.*` colours and a paper grain strength. `TodayScreen.tsx` renders the brief's sections as one list on a `.letter-paper` sheet; `Envelope` draws a `WaxSeal` instead of stamp + postmark.

**Tech Stack:** FastAPI + Pydantic, Next.js, Tailwind, next/font, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-05-brief-letter-design.md`

## Global Constraints

- No colours, sizes or text outside `ui/theme/` and `ui/strings/en.json` (`npm run check:hardcode`).
- Fonts load through `next/font/google` in `ui/theme/fonts.ts`; no runtime downloads.
- Letter fonts, in order: `playpen` (default), `kalam`, `book` (Newsreader), `shantell`, `merienda`, `cormorant` (italic), `fraunces` (soft italic).
- Numerals: lower-roman with a trailing ".", italic Cormorant, `status.danger` colour.
- Every bug fix adds a test; contracts change in Pydantic first, then `npm run contracts`.

## Review Focus

- A brief with only a lead line (no New, no Still open) still shows one numbered line.
- A brief with no `prep_sections` (old plain text) still shows, on the paper, without numbers.
- Zero overdue tasks: the footer has no overdue part; the line under the brief keeps due-today and the reminder.
- Nothing done since yesterday: no P.S.
- Dark theme: seal and paper come from the dark theme's tokens (no light-only values).

---

### Task 1: `letter_font` setting (backend)

**Files:** Modify `backend/src/nexusai/contracts/settings.py`, `backend/src/nexusai/kernel/defaults.toml`; Test `backend/tests/test_settings.py` (or the file that already tests `settings.update`).

**Produces:** `LetterFont = Literal["playpen","kalam","book","shantell","merienda","cormorant","fraunces"]`; `Settings.letter_font: LetterFont`; `UpdateSettings.letter_font: LetterFont | None`.

- [ ] Test `test_letter_font_defaults_to_playpen_and_saves`: `settings.get` → `letter_font == "playpen"`; `settings.update(letter_font="kalam")` → `"kalam"`; an unknown value is rejected.
- [ ] Run it; fails.
- [ ] Add the Literal, fields and `letter_font = "playpen"` in `[settings]`.
- [ ] `uv run pytest -q <file>` passes; ruff, mypy pass.
- [ ] `npm run contracts` in `frontend/`; commit.

### Task 2: Letter font role, seal colours, paper (theme)

**Files:** `frontend/ui/theme/font-catalog.ts`, `fonts.ts`, `schema.ts`, `css.ts`, `themes/nexus-light.json`, `themes/nexus-dark.json`, `ThemeProvider.tsx`, `tailwind.config.ts`, `app/globals.css`; Test `frontend/tests/theme.test.ts`.

**Produces:** `LETTER_FONTS` (id → `{ font: FontId, italic: boolean, soft: boolean }`) and `type LetterFont`; CSS `--type-family-letter`, `--type-letter-style`, `--type-letter-soft` set by `:root[data-letter-font="<id>"]` and `[data-letter-font-preview="<id>"]`; Tailwind `font-letter`; colours `seal.wax`, `seal.light`, `seal.shade`, `seal.cut`; `texture.paper` number and `--texture-paper-image`; class `.letter-paper`.

- [ ] Tests: every `LETTER_FONTS` font is in `FONT_CATALOG.letter` and loaded; generated CSS contains `[data-letter-font="playpen"]` and `--color-seal-wax` for both themes.
- [ ] Run; fails.
- [ ] Load Playpen Sans, Kalam, Shantell Sans, Merienda, Cormorant Garamond (italic 500) in `fonts.ts`; add `letter` role; `fontLettersCss()` in `css.ts`; schema + both theme files; `letter-font` attribute in ThemeProvider (default `playpen`); `.letter-paper` (stamp paper + paper grain, radius-lg, shadow-raised) and `.font-letter` in globals.
- [ ] `npx vitest run tests/theme.test.ts` and `npm run typecheck` pass; commit.

### Task 3: Brief font in Settings › Appearance

**Files:** `frontend/ui/primitives/Select.tsx`, `frontend/ui/features/settings/AppearanceSettings.tsx`, `frontend/ui/strings/en.json`.

**Consumes:** `LETTER_FONTS`, `letter_font` setting. **Produces:** `SelectOption.letterFont?: string` (draws the option in that letter font).

- [ ] Add a "Brief font" `Field` + `Select` under the Font tiles; options labelled from `settings.letterFont.<id>`, each previewed in its own font.
- [ ] `npm run check` passes; commit.

### Task 4: The brief as a letter, the seal, feedback and footer

**Files:** `frontend/ui/features/today/TodayScreen.tsx`, `frontend/ui/primitives/Envelope.tsx`, create `frontend/ui/primitives/WaxSeal.tsx`, `frontend/ui/strings/en.json`, `frontend/e2e/work.spec.ts`, `frontend/ui/DESIGN_DIRECTION.md`.

**Consumes:** `.letter-paper`, `font-letter`, `seal.*`.

- [ ] `BriefSections`: one `<ol data-testid="brief-lines">` of lead, then new, then open lines (each a `BriefLineRow`), roman numerals in the margin; P.S. from `prep_done` (opens the done list); signed `— {lead}`. Plain-text briefs keep `Markdown` on the paper.
- [ ] `WaxSeal({ day, time, from })`: theme colours only; `Envelope` takes `seal` in place of the stamp + postmark.
- [ ] Feedback box with labelled Yes / Not really / Tell Posty what to change; footer: covers · overdue link (`today-overdue`, only if overdue) · sources count; drop Open session. `DueLine` drops overdue.
- [ ] Update the e2e test: overdue link sits in the brief footer when a brief exists, otherwise in the due line.
- [ ] `npm run check` passes; build and check on the real page in the browser; commit.

### Task 5: Record it

- [ ] `CHANGELOG.md`, `docs/FEATURES.md` (NTF-3b), the guide pages; `make check`; merge to main.
