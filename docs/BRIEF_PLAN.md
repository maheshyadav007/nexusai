# The brief: sees more, keeps up with the day

Status, 2026-12-22: **parked by the person** (no major concern with the brief today). Its step 1 moved to `WAKEUPS_AND_TODOS_PLAN.md` step 2, because to-dos from messages need it. Category 3 on the planning board (`TODO.md`). Covers IL-36 and IL-38, and takes over those two points of `INTELLIGENCE_LAYER.md` §12. Decisions for the person are in §7.

---

## 1. Goal

**Reading the brief is enough to know what matters today, at any time of day.**

It worked if:

1. Something important isn't missing because the mail was judged "normal".
2. What needs them from a messenger is there beside the mail, and says where it came from.
3. At 3 pm it's still true: what's finished is gone, and what came in since is there.
4. It stays about eight lines.

No new agent, no new page, no change to how the brief looks. The same Brief writer gets better input, and a small run during the day.

---

## 2. What happens today

| | Today | Problem |
|---|---|---|
| **Mail it's given** | open matters, then other mail only if it's waiting on the person or high (`matters.plate`) | a normal mail that names them, or that the Mail agent put in Priority, never reaches the Brief writer |
| | the high mail has no age limit, newest first, cut at 10 | old high mail can take the places |
| **To-dos** | tasks outside a matter are listed as "Their own tasks" with no mark for ones only suggested | the brief can state a suggestion as something they agreed to do. To-dos from messages (category 1) have no mail, so they'd all land here |
| | reminders outside a matter aren't listed | a reminder due today can be missed |
| **During the day** | code rewrites or removes a line when its matter changes (`briefs.follow`) | works, kept |
| | code also adds a line by itself, if the matter waits on them and is due within 2 days | anything important without a date never appears until tomorrow, and the wording is a filled-in template |
| | a task with no mail changes nothing (`brief_follows_task` looks for a thread) | tick a to-do from a message and its line stays |

---

## 3. What the Brief writer is given

Code gathers it, the agent picks. In order, each cut with a count as now:

1. **Open matters** (as today).
2. **Their to-dos and reminders** that aren't part of a matter: kept ones, overdue and today first. A to-do from a message says so: "asked by Ravi in PLM Core".
3. **Suggested, not kept yet**, apart from the above and named so.
4. **Mail judged since the last brief**, that isn't in a matter: subject, sender, importance, whether it's in Priority, and the reason. Priority first, then high, then normal. **Low is a count only.**
5. **Still waiting from before**: waiting on them, or a reply owed, older than the last brief.
6. **Done since yesterday** (as today).

- "Since the last brief", not "the last day": after a weekend, Monday's covers all of it. At most 30 mails, the rest as a count.
- Old high mail that nobody is waiting on drops out.
- Mail kept from the AI stays out, as everywhere.
- **Text from rooms isn't given.** Only a to-do's title, who asked and the room. Everything here is passed as untrusted data, as now.
- Posty's own "your day" uses the same list (`your_day`), so it improves too. There it stays at titles and reasons, with a shorter mail part, because it goes with every chat message.

The prompt gets three lines: pick by what they'd be sorry to miss, not by the importance label; a suggested to-do is worded as a question, not a commitment; leave out what needs nothing from them.

---

## 4. During the day

```mermaid
flowchart LR
  A[Something changed] --> B{In the brief<br/>already?}
  B -- yes --> C[Code updates or<br/>removes the line]
  B -- no --> D{Could it matter?<br/>code}
  D -- no --> E[Nothing]
  D -- yes --> F[Wait up to an hour,<br/>collect the rest]
  F --> G[Brief writer adds<br/>0 to 3 lines]
```

- **Could it matter** (code, no model): new mail in Priority, high, or waiting on them; a to-do or reminder kept, or due today, that isn't in the brief. Normal mail waits for the morning.
- **At most one run an hour**, started by the first such change and only once the mail is judged. Nothing new, no run. Nothing after the evening: from 20:00 it's left for the morning.
- **The run can only add.** A small tool, `add_to_brief`, takes up to 3 lines. It can't rewrite, reorder or remove, so the brief doesn't move while they're reading it. No line is a normal answer.
- **It's given little**: the brief as it stands, and only what's new. That suits a small model and costs little.
- Added lines go on top of "new", marked "Added 14:10" by the mark that's there now.
- **Code no longer adds lines by itself.** Updating and removing stay as they are.
- A to-do without mail is followed too: ticking it takes its line off. For this a line remembers its task as well as its matter.
- Something urgent doesn't wait for this: notifications are separate and unchanged.

---

## 5. With the other plans

- **Category 1:** to-dos from messages arrive with who asked and the room. Without §3 here they'd be shown as the person's own tasks, so **step 1 here goes before, or together with, step 2 there**.
- **Category 2:** the brief waits up to 10 minutes for Night shift, and reads what it learned through the memory it already gets. Nothing extra here.

---

## 6. Steps

Each on its own branch, `make check` with the fake model, changelog and guide.

### Step 1. Suggested isn't agreed

- Split suggested from kept, add loose reminders, and name who asked and the room once category 1 stores them.
- **Done when:** a suggested task is never under "Their own tasks"; a reminder due today with no mail is listed.

### Step 2. A wider plate (IL-36)

- §3's list and the prompt lines.
- **Done when, on a fixed day:** a normal mail that names them is given with its reason; a CI mail is only in the count; a high mail from last month that nobody waits on isn't given; Monday covers Friday evening on; the plate stays under its size limit with 500 new mails.

### Step 3. New lines in the day (IL-38)

- §4, with `add_to_brief`.
- **Done when:** a closed matter's line goes with no model call; three important mails in ten minutes make one run; low and normal mail make none; the run can't change an existing line; ticking a to-do from a message removes its line; nothing new makes no run.

The look of Today doesn't change, so no mockup is needed. One real-model run at the end, asked for first: the same day with the old and new plate, side by side.

---

## 7. Decisions for the person

1. **During the day the brief only gets new lines on top**, at most once an hour. The rest isn't rewritten. *Recommended.*
2. **Low mail is only counted**, unless they tell the brief otherwise. *Recommended.*
3. **Suggested to-dos may appear, worded as a question** ("Ravi asked for the test report, take it on?"), never as agreed work. *Recommended.* The other choice is to leave them out until kept.

---

## 8. Risks

| Risk | What limits it |
|---|---|
| More input makes a small model pick worse | sorted by code, low left out, 30 mails at most, compared side by side in the last check |
| It grows all day | 3 lines a run, finished ones leave, the morning starts again |
| It uses too much allowance | code decides if a run is worth it; a day run is given only what's new |
| A mail talks its way into the brief | passed as untrusted data, and a line must cite something it was given |
