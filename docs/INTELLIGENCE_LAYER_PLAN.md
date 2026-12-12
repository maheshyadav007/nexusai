# The intelligence layer: Posty, the Mail agent, the Brief agent

Status: **plan v2, 2026-12-12 (v1: 2026-12-11, tag `intelligence-plan-v1`). Not built.** For the person to approve before any of it is built. Blueprint with diagrams (what's fed, what's saved where, the learning loop): `INTELLIGENCE_BLUEPRINT.md`; rows: `CORE_FEATURES.md` §17.

> **The idea (v2, 2026-12-12).** Agents carry the product: **Posty** (talks to you and acts), the **Mail agent** (judges what reaches you) and the **Brief agent** (writes Today). The whole layer is **typed input → action → typed output**: everything an agent is told is a typed item, everything it does is a typed tool call, everything it returns is typed and names who reads it. Bodies stay free text, so the model judges meaning and the harness isn't a cage. Any personal source (mail today, messages and notes next) enters as the same `Input` item, so a new source is an adapter, not a rebuild.

---

## 0. v1 → v2 (2026-12-12)

v1 is kept at git tag `intelligence-plan-v1` (`git show intelligence-plan-v1:docs/INTELLIGENCE_LAYER_PLAN.md`). The sections below §0 are v1's, still valid where §0 doesn't replace them.

**What we found in v1 (checked in `knowledge.py` and the blueprint):**
1. A part is only `(name, text)` (`gateway.Layer`). After building, nobody knows which preference, fact or correction is inside, who wrote it, its trust or version. "Why" can't point at a line; a part can't be turned off or measured alone.
2. "What it learned" mixes memory, facts, corrections and signal lines in one bucket.
3. The builder branches per agent (`if is_mail`, `if agent == "daily-prep"`), not by the `context:` list.
4. History is kept six ways; proposals two ways; the learning loop has two "3 times" counters.
5. Output fields don't name who reads them; `learned` writes free markdown into memory.
6. Everything assumes email. Messages already have their own contract (`MESSAGES_CONTRACT.md`) and notes would need a third path.
7. v1's opening rule ("on a low-capability model, every rule that can be decided by code is decided by code") is the cage we rejected on 2026-12-12.

**Published designs compared (2026-12-12):** OpenAI Codex treats the prompt as a list of typed items with a lifecycle; Google ADK keeps sessions, events and memory as the source of truth and compiles a working context per call, with state changes as deltas in events; Anthropic types the envelope (skill frontmatter) and keeps the body free, loads just in time, and warns against hard-coded logic in prompts; 12-factor agents treat tools as structured outputs that code executes; Manus keeps a stable prefix and deterministic serialization. None types the meaning of instructions.

**v1 and v2 side by side:**

| | v1 | v2 |
|---|---|---|
| What an agent is fed | 7 fixed parts, each a name plus text | Items of declared kinds, in the same 7 groups and order |
| Choosing what's fed | Code branches per agent | The agent file's `context:` kinds |
| Add, remove, merge | Edit builder and prompts | Add or drop a kind; merge = migration + one renderer |
| Who wrote it, how trusted | Lost after building | On every item; kept in the run record |
| History and Undo | 6 stores, 6 ways | One event per item change, old and new value |
| Proposals | 2 places | An item with status `proposed` |
| Learning | Separate counters | One counter over `correction` items from mail, brief and Posty |
| Outputs | Typed, readers unknown | Typed; each field names its reader; a test checks it |
| Inputs | Email only | One `Input` contract for every source; mail is the first adapter |
| Guiding rule | Code decides every rule it can | Typed headers, free bodies, typed outputs; code settles only what it acts on |
| "Code facts" box | Empty planned part | A `signal` kind, off until a check shows it helps |

**Sources (personal gateways).** Every source is a plugin that turns what it gets into one `Input` item: source, id, conversation, time, from, to, cc, participants, mentions, own text, quoted text, files, origin (from others or yours), AI level (off · when asked · on), and `meta` for the rest. From-others input is untrusted and judged by the Mail agent with that source's know-how pack; your own input (notes) is read by Posty when asked, and what it finds is proposed, never saved silently. Rules, AI level, matters and the brief work on the `Input` header, so they work for every source.

**What stays outside items:** mail, messages, notes, matters, tasks and judgements are product data. They reach an agent as a run-time `input`, `matter` or `plate` item built by the builder, not stored as items.

**Costs, honestly:** a builder change at the heart of all agents (needs prompt snapshots first); a migration if the stores are ever merged; header-only loading needs real-model checks (allowance) before it's turned on; corrections stay in their own tables and only appear as items.

**How to proceed (replaces §7's order):**
1. **Prompt snapshots** of Posty, Mail and Brief as they are today. Every later step shows as a diff. *(v1 step 0)*
2. **`Item` contract and registry over today's stores.** No data moves. Head-and-leg test. The run record stores item ids and versions. *(IL-25)*
3. **Builder reads `context:` kinds**, stable order, input last; per-agent branches go. Snapshots must match apart from the intended order. *(IL-1)*
4. **Posty is the only writer; `propose_item` for Mail and Brief**; `memory_proposals` and free `learned` go; old prompt paths moved once. *(IL-27, v1 step 0b)*
5. **One history:** every item change an event with old and new value; version picker and Undo read it. *(IL-26, IL-4)*
6. **`Input` contract; mail sync as the first adapter**, messages ingest mapped to it; matters link any input; AI level and rules on the header. *(IL-28)*
7. **One learning loop** over correction items; re-judge on the item event. *(IL-29)*
8. Then v1's remaining steps in their order: shared know-how, matters check, the Brief agent chooses, preferences by meaning, replies owed, the agent page (**mockup first**), Needs you (**mockup first**), one real check with the person's OK.
9. **Last, only if it still pays:** move item stores into one `items` table.



## 1. What's wrong today (seen on the real app, 2026-12-11)

- **Mail you're not directly in reaches the brief.** On the real app the bell listed 6 "Urgent mail" that were all machine-sent, and the brief led with them. At work the same gap lets PLM notices, Swarm reviews, tickets and forwards in.
- **The brief and Needs you pick mail by the model's verdict alone.** `mail_agent.needs_them()` takes any thread with `status = waiting_on_you` or `importance = high`. Nothing checks *how* the mail reached you.
- **How mail reached you is told to the model as prose.** `signals._addressed()` writes lines like "addressed to the person alone" into the prompt. The model may weigh them or ignore them, and the brief never sees them.
- **Your preferences are text in the prompt.** `personalization.layer` adds "Approved preferences" as a section. A weak model can skip a line in a long prompt. "Keep PLM out of my brief" works only as well as the model reads it.

What already works and stays:
- **Who you are:** `system/me.json` (`mentions.py`): your names, ids, team names and look-alike names, used to find a mention in a reply's own words (not the quoted mail, not a greeting).
- **One place for instructions:** the `preferences` table, scoped by agent, account, sender and topic, with versions and approval (`docs/PREFERENCES_PLAN.md`).
- **Corrections:** `feedback.layer` (what you moved or re-marked).
- **Tool mail detection:** header rules and the Automated folder (kept from the AI), sender groups (`grouping.py`: bulk headers, no-reply, one-way), subject kinds (`subject_kinds.py`), and PLM/Swarm starter folders with Exact subject prefixes.
- **Mentions on tool threads:** a person's reply on a PLM thread that names you already notifies you (`mentions.py`).

Checked in the code and the real Home, 2026-12-11:
- Preferences **are** added to the prompt: Posty sees all, the Mail agent its mail ones, the Brief agent its brief ones.
- **A topic preference applies only if its exact word is in the email** (`personalization.layer`: substring match). "Keep hiring mail out" misses an email about "recruitment". Fix: match by meaning (the semantic index), not by the word.
- **The brief's list of mail is picked in code before the model sees it**, on the model's status and importance only. "Always show X" can't add what isn't on that list, and "keep X out" relies on the model dropping it, with nothing checking.
- **The real Home has no "who you are" list** (`system/me.json` is missing) and `prompts/personal/` is empty, so "names you" falls back to the first name found in sent mail.

The model keeps every judgement that needs meaning: what matters, whether a reply is needed, what the brief says. Code only settles plain facts (were you in To, named, in the thread) and holds what you said plainly.

---

## 2. How it reached you: dropped (2026-12-12)

Planned: code works out one label per email (reply / named / direct / cc / forward / tool / broadcast) and gives it to the agents. **Dropped, not left as an empty part.** The model already sees From, To and Cc with the person marked, the thread and the text; automated mail is taken away before any model reads it (PM-8); the person's names and teams are in About you; preferences cover the rest. A first-match label would only repeat that, lose facts (Cc'd *and* named) and steer a weak model (a PLM approval request labelled `tool`). Nothing in code decides by it either: Needs you, replies owed and the brief go by the agents' verdicts.

**Bring it back only if** a check shows the Mail agent misjudging who mail is for (Cc vs To, named in a forward) with these parts in place. It would then be a new part named in the agents' `context:` list, which the builder already allows, so nothing is reserved for it now.

---

## 3. Who decides what (agreed 2026-12-11)

Three levels, each doing what it's good at:

1. **Rules (built).** Header rules, Exact folders and the Automated folder take machine mail away before any model reads it.
2. **The Mail agent judges every email.** Importance, status, next action, folder, and a reason saying why. It reads To, Cc and the text itself and judges: Cc'd while someone else is addressed is a teammate's mail, not theirs.
3. **The Brief agent decides what's shown.** It gets the judged mail with each reason, and picks what's worth the person's morning, by its prompt and their preferences. Code no longer pre-cuts its list to "waiting on you or high" only.

**Direct involvement is the key** (prompt rule for both agents): mail where they're addressed (To, or named in the new words) or that answers their own thread. Cc with someone else addressed, a plain forward, and tool mail stay out unless their preferences say otherwise.

## 4. Every agent in three parts the person can see and change

| Part | What it holds | Who edits |
|---|---|---|
| **1. Built-in prompt** | The job, how to judge, safety. Prefilled with **corporate noise**: PLM, Swarm, GitHub/Gerrit, Jira and tickets, CI/build mail, automated systems, newsletters, advertisements, all-hands and mailing lists. Stays out of the brief and is low importance unless it names them or answers their thread. | Us. The person can read it. |
| **2. Your preferences** | What matters to them, people and projects that count, noise they want after all ("show me GitHub reviews on my repos"), noise they add ("Kept out: HR newsletters"). Beats part 1 when they conflict. | The person: in chat with Posty, from a brief line, or on the page. |
| **3. Output style** | Brief: length, order, what goes first, tone. Mail: how reasons and drafts read. | The person, same places. |

- One page per agent (Posty, Mail agent, Brief agent) shows the three parts. Today they're spread over Memory › instructions, Your agents and Settings › You. **Mockup first.**
- Topic preferences match by meaning (the semantic index), not the exact word.
- What's said in chat or on a brief line is shown before it's saved (Use it / Keep mine), as now.

## 5. Knowing a reply is needed, and getting it ready

The model decides, the app tracks it:

1. **The Mail agent decides:** `next_action = reply` as today, from what it reads. No code candidate step (§2 dropped).
2. **Draft ready:** for a reply it decided on, the Mail agent drafts it (it drafts only when clearly needed today). The draft waits in Drafts; nothing is sent. Your `draft` preference can turn this off or on per sender.
3. **Replies owed:** a reply you haven't sent after a while shows in Needs you under **Replies owed**, oldest first, with the draft one click away (NY-4: Reply opens it). It clears itself when you reply (NY-5).
4. **Chasing:** your own message that asks something and gets no answer becomes `waiting_on_others` with a follow-up date (built); it shows under **To chase** when due.

**Acting on it:** everything the agents do follows Allow / Ask / Off and YOLO, as now (no forced asks). Drafts, tasks and reminders are made; sending, moving and deleting go through the tool rules.

---

## 6. What each agent gets, in order

| | Posty | Mail agent | Brief agent |
|---|---|---|---|
| 1 | Your instructions (all) | Your instructions for mail + this sender/topic | Your instructions for the brief |
| 2 | About you, who you are (`me.json`) | About you, who you are | About you |
| 3 | Memory | Your corrections for this sender | Your reactions to past briefs |
| 4 | The chat and what you attached | Counted facts (who you reply to) | The plate: judged mail with reasons (§3) |
| 5 | Tools | The conversation, newest first | Matters and open work |

The Brief agent never sees ungated mail, so it can't put PLM in the brief by mistake. The ranking of the plate is done in code: your important people and topics first, then who's waiting and how long, then due dates.

---

## 6a. Coherence: Posty sets things up, the other two follow (added 2026-12-11, later)

```
   the person ──talks to──▶ Posty ── the only writer of preferences, memory, rules
                              │ sets how they work
                 ┌────────────┴────────────┐
                 ▼                         ▼
            Mail agent ──links mail──▶ matters ──▶ Brief agent
                 └───── both only *propose* a change, Posty or the person decides ─────┘
```

Seen in the code (2026-12-11):
- **Three agents can write preferences.** `save_preference` is in Posty's, Mail's and Brief's tools (`tools.py:1334/1387/1428`). Brief saves a "lasting wish" from a reaction on its own. Mail keeps `learned` notes without asking.
- **What each agent gets is hard-coded.** `knowledge.layers_for` and `prompts_builder.build_layers` branch on `agent == "daily-prep"` and `is_mail`, and `personalization.layer` has its own purpose map. A fourth agent, or moving a layer, means editing three files.
- **Old instruction paths are still read.** These are the Prompts-tab extra text (`Home/prompts/agents/`) and `Home/prompts/personal/`. Both are empty on the real Home since the move to preferences (2026-11-29), but they're still read as separate layers.
- **One prompt mixes several jobs.** `mail.md` (128 lines) mixes role, judging, output fields, writing and examples. There are also 16 run prompts in `mail/nexusai/prompts/`, half of them `-model` variants.
- **No test records the full prompt**, so a change can alter what an agent receives without anyone seeing it.

The change:
1. **Posty is the only writer.** `save_preference` is removed from Mail and Brief. They call `propose_preference` instead, and it shows as Use it / Keep mine in Posty's chat and in Needs you (NY-6). Mail's `learned` notes stay untrusted until Posty or the person accepts them, as scoped facts already are.
2. **One prompt shape for every agent**, always in this order: *Role* → *Know-how* (corporate noise and the §2 rules, as files shared by Mail and Brief) → *About you* → *Your preferences* → *What it learned* (memory, facts, corrections, counts, each marked how sure it is) → *This task* (mail last, inside `<untrusted>`) → *Output* (fields, how to write, examples). This is the same as §4's three parts plus the data, so the agent page shows exactly what the model gets.
3. **Each agent's frontmatter declares what it takes**, for example `context: [noise, about, preferences, learned, mailbox]`. One builder reads it, and the `if agent == …` branches go away. Adding an agent means adding one file.
4. **The old paths go.** Anything found in `prompts/agents/` or `prompts/personal/` is moved into preferences once, and those layers are removed.
5. **The Mail agent's output is grouped by intent.** *What it is* (`kind`: person / automated / tool / broadcast) · *What it wants* (`ask`: one line on what exactly they must do; `asked_by`; `due`; `status`; `next_action`) · *How much it matters* (`importance`, `notify`, `reason`, `confidence`) · *Where it goes* (`folder`, `matter`, `updates`, `finished`) · *Extras* (`draft`, tasks and reminders, `question`, and `learned`, which becomes a proposal). We check whether each of the 16 run prompts is still needed.
6. **Matters and links.** Check `MATTERS_PLAN.md` §5–7 (certain links, validator, close one close the rest) against the code and list what's missing. Posty gets merge, split and link by chat.

Easy to check:
- **Prompt snapshots:** one test per agent builds the full prompt on a fixed fake mailbox and compares it with `backend/tests/prompts/<agent>.txt`. Every change to what an agent receives is a diff in review.
- **Golden cases:** about 20 emails each for Mail and Brief, with the expected fields. They run on the fake model in `make check` to test the wiring, and on the real model only when the person asks.

## 7. Steps, each small and tested

0. **Prompt snapshots** of Posty, Mail and Brief as they are today (§6a). This changes nothing the agents do, and every later step shows up as a diff against them.
0b. **One builder from frontmatter, Posty as the only writer, old paths moved** (§6a 1–4). *No UI.*
1. ~~How it reached them, at sync~~: dropped (§2).
2. **Corporate noise and direct involvement as a shared know-how file**, read by `mail.md` and `daily-prep.md`, with examples. Its output is grouped by intent (§6a 5).
2b. **Matters check** (§6a 6): list the gaps first, then fix them.
3. **The Brief agent chooses**: its list widens from "waiting on you or high" to all judged mail of the last day with reasons; it picks by prompt and preferences. Fake-model tests that the prompt and preferences reach it. Then running updates (NY-10): new matters during the day go to the Brief agent in batches; code only updates or removes lines.
4. **Preferences by meaning**: topic match through the semantic index, not the exact word. Test: "hiring" reaches a "recruitment" email.
5. **Replies owed + drafts ready** (§5).
6. **One page per agent with its three parts** (§4). **Mockup first.**
7. **Needs you list (NY-2, NY-4)**. **Mockup first.**
8. **Real check on corporate-like mail** with the real model, once, with the person's OK (it spends allowance): does the brief keep out PLM/Swarm/GitHub/forwards and keep what names them. Then PC-8 and PC-10, mockups first.

New rows on the core list (added before building, in both files):
- ~~PM-10 How it reached you~~: dropped 2026-12-12 and removed from the list (§2)
- **PM-11** Brief shows mail you're directly in; corporate noise stays out unless your preferences say otherwise
- **PM-12** Each agent's built-in prompt, your preferences and output style, on one page you can edit
- **PM-13** Replies owed found by themselves, with a draft ready

---

## 8. Open questions

1. **When a reply counts as owed:** after 4 working hours? Next morning?
