# The intelligence layer: Posty, the Mail agent, the Brief agent

Status: **plan, 2026-12-11. Not built.** For the person to approve before any of it is built.

> **The idea.** Three agents carry the product: **Posty** (talks to you and acts), the **Mail agent** (judges every email) and the **Brief agent** (writes Today). All three run on **your context first**: who you are, what you told them, what you corrected. What reaches your brief and Needs you is mail **meant for you**: a reply in your thread, mail addressed to you, or mail where someone names you. Forwards, tool mail (PLM, Swarm, tickets, alerts) and broadcasts stay out unless you ask for them.
>
> On a low-capability model, a rule the model is only *told* gets broken. So every rule that can be decided by code **is decided by code**. The model judges only what code can't.

---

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

## 2. One new fact per email: how it reached you

Code works this out at sync, **before any model runs**, and saves it on the thread as `addressed`. One value, the first that fits, in this order:

| Value | When | Example |
|---|---|---|
| `reply` | The newest incoming message answers a thread you wrote in. | Priya replies to your question about the build. |
| `named` | Its own new words (above the quoted part, not a greeting or signature) name you, your id, your @-tag or your team. Uses `mentions.named_in`. | "@Mahesh please check the BOM" on a PLM thread. A forward with "Mahesh, can you look at this?" on top. |
| `direct` | From a person, you're in To, and there are only a few people on it (≤ 3 others: a setting). | Your manager writes to you and one colleague. |
| `forward` | Subject starts `Fwd:`/`FW:`/`Fw:` (or the body is mostly a forwarded block) and the new words don't name you. | Someone forwards a release note with "FYI". |
| `tool` | Sent by a system: bulk/list headers, no-reply sender, a sender group marked automated, an Automated or Exact tool folder (PLM, Swarm, Jira, tickets, CI), or a subject kind the sender repeats. | PLM change notice, Swarm review request, ticket update, build failure. |
| `cc` | You're only in Cc. | |
| `broadcast` | To a list or many people. | All-hands, team announcement. |

Notes:
- `named` and `reply` beat `tool`: a person writing in a PLM or ticket thread and naming you **is** for you. A plain PLM notice that lists you as an approver is `tool`.
- `forward` loses to `named`: a forward with your name and an ask on top is for you.
- This is a fact, not a judgement, so it's tested with plain unit tests and it never changes between runs.
- The Mail agent is **given** the value in one line ("How it reached them: forward, their name isn't in it"), so it doesn't have to work it out.

---

## 3. Who decides what (agreed 2026-12-11)

Three levels, each doing what it's good at:

1. **Rules (built).** Header rules, Exact folders and the Automated folder take machine mail away before any model reads it.
2. **The Mail agent judges every email.** Importance, status, next action, folder, and a reason saying why. It's given the §2 fact ("You're in Cc; the mail asks Arun, not you") and judges with it: Cc'd while someone else is addressed is a teammate's mail, not theirs.
3. **The Brief agent decides what's shown.** It gets the judged mail with each reason and how it reached them, and picks what's worth the person's morning, by its prompt and their preferences. Code no longer pre-cuts its list to "waiting on you or high" only.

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

Code finds the candidates, the model confirms, the app tracks them:

1. **Candidate (code):** `addressed` is `reply`, `named` or `direct`, the last message is from someone else, and its new words ask something: a question mark, or a request ("can you", "please", "could you", "let me know", a date asked for). Plus your history: you've replied to this sender before.
2. **Confirm (Mail agent):** `next_action = reply` as today, now with the candidate fact in its task. If the model says no reply is needed on a strong candidate, it has to give a reason (`review_reason`), so a miss can be seen.
3. **Draft ready:** for a confirmed reply on `reply`/`named`/`direct` mail, the Mail agent drafts it (it drafts only when clearly needed today). The draft waits in Drafts; nothing is sent. Your `draft` preference can turn this off or on per sender.
4. **Replies owed:** a confirmed reply you haven't sent after a while shows in Needs you under **Replies owed**, oldest first, with the draft one click away (NY-4: Reply opens it). It clears itself when you reply (NY-5).
5. **Chasing:** your own message that asks something and gets no answer becomes `waiting_on_others` with a follow-up date (built); it shows under **To chase** when due.

**Acting on it:** everything the agents do follows Allow / Ask / Off and YOLO, as now (no forced asks). Drafts, tasks and reminders are made; sending, moving and deleting go through the tool rules.

---

## 6. What each agent gets, in order

| | Posty | Mail agent | Brief agent |
|---|---|---|---|
| 1 | Your instructions (all) | Your instructions for mail + this sender/topic | Your instructions for the brief |
| 2 | About you, who you are (`me.json`) | About you, who you are | About you |
| 3 | Memory | Your corrections for this sender | Your reactions to past briefs |
| 4 | The chat and what you attached | **How it reached you** + counted facts | **The plate, already gated** (§3) |
| 5 | Tools | The conversation, newest first | Matters and open work |

The Brief agent never sees ungated mail, so it can't put PLM in the brief by mistake. The ranking of the plate is done in code: your important people and topics first, then who's waiting and how long, then due dates.

---

## 7. Steps, each small and tested

1. **How it reached them, at sync** (backend, no model): reply / named / direct / Cc-with-someone-else-addressed / forward / tool / broadcast. Unit tests per case (forward with their name on top, PLM notice vs PLM comment naming them, Swarm, GitHub, ticket, Cc where Arun is asked). *No UI.*
2. **Corporate noise and direct involvement in the built-in prompts** (`mail.md`, `daily-prep.md`), with examples. The Mail agent gets the step-1 fact in one line.
3. **The Brief agent chooses**: its list widens from "waiting on you or high" to all judged mail of the last day with reasons; it picks by prompt and preferences. Fake-model tests that the prompt and preferences reach it.
4. **Preferences by meaning**: topic match through the semantic index, not the exact word. Test: "hiring" reaches a "recruitment" email.
5. **Replies owed + drafts ready** (§5).
6. **One page per agent with its three parts** (§4). **Mockup first.**
7. **Needs you list (NY-2, NY-4)**. **Mockup first.**
8. **Real check on corporate-like mail** with the real model, once, with the person's OK (it spends allowance): does the brief keep out PLM/Swarm/GitHub/forwards and keep what names them. Then PC-8 and PC-10, mockups first.

New rows on the core list (added before building, in both files):
- **PM-10** How it reached you, given to the Mail agent with each email
- **PM-11** Brief shows mail you're directly in; corporate noise stays out unless your preferences say otherwise
- **PM-12** Each agent's built-in prompt, your preferences and output style, on one page you can edit
- **PM-13** Replies owed found by themselves, with a draft ready

---

## 8. Open questions

1. **When a reply counts as owed:** after 4 working hours? Next morning?
