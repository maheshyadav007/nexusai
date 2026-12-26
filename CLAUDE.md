# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

NexusAI is a local-first AI work OS (mail, documents, notes) with agents whose work is visible, approvable and undoable. A Next.js UI (`frontend/`, port 4000) talks to a local Python backend (`backend/`, FastAPI, port 4100). `desktop/` is the Electron wrapper. `archive/` is old work, for reference only; don't edit or import from it.

## Commands

Needs `uv` and Node 22 (`.nvmrc`). On Windows without `make`, use `node scripts/dev.mjs setup|start`.

```sh
make setup        # uv sync + npm ci
make start        # backend + frontend on the production build, rebuilt only if the frontend changed (use this to try the app)
make run          # backend + frontend on the last build, at once
make dev          # dev servers; pages compile on first open, so it's slow
make check        # everything CI-like: ruff format/lint, mypy --strict, import-linter, pytest, frontend check (no speed tests)
make speed        # 100,000-message mailbox speed targets (pytest -m speed); not run by default, only when asked
make test-start   # a second instance on 4001/4101 with its own Home, secrets and build (.test-instance/, frontend/.next-test/)
make test-start COMPANY=1   # also runs a fake company POP3/SMTP server (sign in admin/admin)
make test-reset   # wipe .test-instance/
```

Backend (from `backend/`):

```sh
uv run pytest -q tests/test_mail_sync.py              # one file
uv run pytest -q tests/test_mail_sync.py::test_name   # one test
uv run pytest -q -k folders                           # by keyword
uv run pytest -q -n auto                              # everything, side by side (about 4 minutes; one at a time takes far longer)
uv run ruff format . && uv run ruff check . && uv run mypy && uv run lint-imports
```

`pytest` skips the `speed` marker by default. `tests/conftest.py` isolates app data, ignores the developer's `.env`, and blocks model downloads. Fakes for servers and models live in `tests/` (`fake_chatgpt.py`, `fake_claude.py`, `fake_gemini.py`, `fake_mail.py`, `fake_pop3.py`, `fake_mcp.py`, `fake_messages.py`, `company_server.py`; `message_worlds.py` acts like any messenger).

Frontend (from `frontend/`):

```sh
npm run check         # typecheck + no-hardcode check + boundaries check + vitest
npx vitest run tests/theme.test.ts
npm run test:e2e      # Playwright (needs: npx playwright install chromium)
npm run test:e2e:all  # the main suite and the core checks side by side (logs in test-results/logs/)
npm run contracts     # regenerate ui/client/contracts.generated.ts from backend Pydantic contracts
npm run theme         # regenerate theme output (runs automatically before dev/build/typecheck)
```

Desktop (from `desktop/`): `npm test`. Releases and Windows CI: `docs/WINDOWS_RELEASE_GUIDE.md`, `./desktop.sh ci-trigger`.

**Evals** (`make eval-mail`, `make eval-skills`, `backend/evals/*.py`) run on the real model and spend the user's ChatGPT allowance. Don't run them without asking. Tests with the fake model are always fine. See `docs/EVALS.md`. Any throwaway backend or scratch Home must set `NEXUSAI_SECRETS_TEST_FILE`, or it reads the real Keychain sign-ins and spends the real allowance. The benchmark (`evals/bench.py`) has a train and a test set: change prompts and code by the train set only, never by the test set.

## Architecture

The rules are in `docs/ARCHITECTURE.md` §1 and are checked in review. The ones that shape most code:

- **No polling inside the app.** Changes emit events and listeners react. The UI gets events over SSE (`api/sse.py`), and they mark TanStack Query data out of date.
- **Modules talk only through contracts.** Commands ("do this"), queries ("tell me this") and events ("this happened") are Pydantic models in `backend/src/nexusai/contracts/`. TypeScript types are generated from them (`npm run contracts`), so change the Pydantic model first.
- **One door each** for model calls (`modules/agent/gateway.py`: masking, rate pacing, logging), tool calls (permissions, approvals, `modules/agent/policy.py`, `guard.py`) and DB writes (repository + transaction that saves the change and its durable event together).
- **State is an explicit state machine** (sessions, mail sync, approvals), never a set of booleans.
- **Every bug fix adds a test.** Dependency versions are pinned exactly.

### Backend layers (`backend/src/nexusai/`)

Imports go one way, enforced by import-linter: `api → modules → kernel → contracts`. `kernel` and `contracts` hold no product logic.

- `kernel/`: event bus (durable events in the same transaction as the change, live events not saved), SQLite/SQLCipher database with numbered forward-only migrations, config (`defaults.toml`), Home folder, secrets/Keychain, vault, logging (structlog JSON with `traceId`).
- `kernel/module.py`: the `Module` class. A module registers `@m.command(...)`, `@m.query(...)` and `@m.on("event.pattern", ...)` handlers. Modules don't read each other's tables.
- `modules/`: `mail` (IMAP/POP3/PST sync, store with FTS5 search and `from:`/`is:` operators, sorting, outgoing), `agent`, `messages` (messenger rooms from source plugins: ingest, tags, outbox; see `docs/MESSAGES_CONTRACT.md`), `documents`, `semantic` (local ONNX embeddings, separate index files), `planner`, `panels`, `notifications`, `connectors` (MCP), `models`, `settings`, `onboarding`, `system`.
- `api/app.py` wires modules into FastAPI. `api/security.py` keeps the server on 127.0.0.1, checks Host/Origin and the install token.

### Agents (`modules/agent/`)

- Agents, skills and the Mail agent's run prompts ship as built-in plugins in `builtin_plugins/<plugin>/`, in Claude Code's plugin layout and field names (`plugin.json`, `agents/<id>.md` with frontmatter then the prompt, `skills/<name>/SKILL.md`, ours under `nexusai`), loaded by `plugins.py`. Prompts that aren't an agent's (`system.md`, `compress.md`, `summary.md`, …) stay in `prompts/`. See `docs/PLUGIN_FORMAT_PLAN.md`.
- Typed messages, events and schedules (`schedule.due`) all start runs through `SessionRuntime.dispatch` (`runtime.py`). Each emits `agent.triggered`, and `trigger_runs` prevents a replayed event from starting a run twice.
- What the model is sent is decided per run in `context.py` (trim by default, compaction is config). Chat display comes from `agent_parts` and is never shortened. Trigger data (such as an email body) goes beside the message for that run only.
- `knowledge.py` builds what the Mail agent knows (profile, corrections, `signals.py` counts, memory, scoped facts, approved preferences, the email last and least trusted). The "What it knows" page uses the same builder.
- `providers.py` (`ReplyReader`) parses streamed replies, including written tool calls on servers without tool calling. Multi-agent coordination goes through `channel.py`/`team.py`.
- The target is good results from a low-capability model, so routing, small prompts, clear tool errors (`tool_errors.py`) and memory matter more than prompt cleverness.

### Frontend (`frontend/`)

- `app/` holds Next.js routes. `ui/` holds everything else. This Next.js version has breaking changes, so read `node_modules/next/dist/docs/` before writing Next-specific code (see `frontend/AGENTS.md`).
- Layers run `features → shell → primitives → theme`, enforced by `scripts/check-boundaries.mjs`. Primitives can't import `client`.
- **One door for components:** screens use `ui/primitives/*`, which wrap Radix and similar libraries. To swap a component, edit its primitive.
- **No hardcoding** (`scripts/check-no-hardcode.mjs`): colors, sizes and spacing come only from theme files (`ui/theme/themes/*.json`, generated by `ui/theme/generate.ts`). User-facing text comes only from `ui/strings/en.json`. It also bans `transition-all`, `uppercase`, heavy font weights, looping animations and gradients (see `ui/DESIGN_DIRECTION.md`).
- Features reach the backend only through the typed client in `ui/client/`, never by calling `fetch` directly.

## The core feature list (the source of truth for what to build)

`docs/CORE_FEATURES.md` (full rows) and `docs/CORE_FEATURES_BRIEF.md` (a few words each, same IDs) list every must-have feature, one testable row each. The goal is better UX with the intelligence first (Priority and the AI's folders ahead of a plain inbox). Every session keeps to it:

- **Build from the list.** Pick the next ❌ rows in section order. Something not on the list goes on it first (a new row with the next ID in its section, in both files) or on the Later list in `docs/UX_MODULES_PLAN.md`; don't build it unlisted.
- **Every row has a check.** One Playwright test per row in `frontend/e2e/core/<section>.spec.ts`, named by its ID ("ML-4 …"), on the made-up mailbox in `e2e/core/mailbox.ts`. A row whose wording changes gets its check changed with it. If a check passes but doesn't test the whole row, the row stays ❌ with a note.
- **Statuses:** ✅ Confirmed (the person looked and said it's right; set by hand, only on their word) · ☑️ Verified (its check passes) · 🟡 Unverified (in the app, no passing check) · ❌ Missing. After building, run `npm run test:e2e:all` from `frontend/` (or only the core checks: `npm run test:e2e:core`) and refresh both files with `node frontend/scripts/core-status.mjs frontend/test-results/logs/main.log`.
- **Commit the list with the work** that changed it, and say in the reply what moved.

## Design language (every screen, every mockup)

Agreed with the person over iterations 2026-11 → 2026-12; `frontend/ui/DESIGN_DIRECTION.md` has the history. Clean, beautiful, organised and logical, from the first draft:

- **Rest clean, reveal on hover.** Meta (addresses, chips, counts' meaning, status/importance, "Saved 10:42", row actions, tick boxes, why-it's-here) stays hidden and appears on hover where the person is looking. Fade it (`opacity-0` + `group-hover:opacity-100` and `focus-within`), don't remove it, so keyboard and screen readers still reach it. Errors and anything needing the person show at once.
- **Right-click, no dots.** Wherever it clears buttons away, an element's actions live in a clean right-click menu (`ContextMenu`) on the element itself: a row, text, a mark, anything. Never three dots or another icon as the way in. The element highlights on hover, so it's clear it can be acted on, and the keyboard's menu key opens the same menu. Short menus: most used first, the destructive one last and apart.
- **Intelligence first.** Priority and the AI's groups before a plain inbox; All mail last. Posty's actions (Ask, Summarize, Draft reply) stay as words; every other header action is an icon with a tooltip, rare ones in the right-click menu.
- **AI shows before it changes.** A rewrite, rule or move from Posty is offered first (Use it / Keep mine); nothing replaces the person's work silently, and anything done has Undo.
- **Short words.** Concise labels, no explanatory sentences in the UI; say what happened and where ("Mail from Sara now goes to Sara", "Kept in Drafts").
- **One system.** Spacing only from the theme scale, one control height and rounding, components only from `ui/primitives` (choice controls: Switch / Segmented / TileGroup / Select / Checkbox list), selected = neutral ink wash. Never repeat what the screen already shows; long lists go behind a link.
- **Logical order.** Most-used first, related things side by side, one place for each thing (one home per feature, same menus everywhere), keys for the common actions.
- **Steps, not long forms.** A dialog with several choices (Hide from AI, New folder, and any like them) is one fixed-size sheet of steps that slide sideways under their names (Mail › Folder › Name): a finished name goes back to it, the footer stays put with the action and its count, what was picked isn't repeated above, and it starts from where it was opened (the right-clicked mail, the group or folder it came from). The `StepSheet` primitive.
- **Keep what's built.** A mockup that redraws other areas doesn't change them; only the area it's for is built.

## Working conventions

- UI or UX changes need a mockup the user approves before you build them. In a plan or review, propose and don't build until told.
- Test mail features against the real Gmail account and the real model when the user asks for that. Never delete anything on Google's server.
- Finish features fully, so the natural next step happens by itself. Work in small steps and keep updates short.
- Plans and feature specs live in `docs/` (`FEATURES.md`, `TODO.md`, `*_PLAN.md`). Read the relevant plan before working on an area. A messenger source plugin follows `docs/MESSAGES_CONTRACT.md`.
- Add what changed for the person to `CHANGELOG.md` with every merge into `main`, newest first, in plain words.
