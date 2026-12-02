---
name: skill-creator
description: Turns what worked in this chat into a skill, and into a routine when asked, so the job is done the same way next time. Use when the person picks /save-as-skill or /save-as-routine, or says "save this", "keep how you did it", "make a skill", or "do this every …".
agents: [session]
needs_tools: [read_chat_steps, list_skills, save_skill, list_routines, team_assign]
version: 2
---
# Saving what worked

A skill keeps how a job is done, so it's done the same way next time. A routine runs it by itself. Write from what happened in the chat, because the person's corrections are the point.

- [ ] 1. Call read_chat_steps. Use only what it returns, not your memory of the chat.
- [ ] 2. Pick the goal.
  - One goal: use it.
  - More than one: ask with ask_user which to save, offering each goal, the last one that ended well first.
- [ ] 3. Skill or not. read_chat_steps says "make a skill" or "too simple for a skill". Too simple: for a skill, say in a sentence that it needs none, and stop; for a routine, skip to step 7 with the goal in one sentence.
- [ ] 4. Call list_skills. If one of theirs already does this job, write it again with the same name, keeping what it had and adding the new corrections.
- [ ] 5. Write the skill and call save_skill:
  - **name:** the job in gerund form, lowercase with dashes, such as `writing-weekly-status`. Name the job, not the occasion: not `ravi-friday`.
  - **description:** what it does, then "Use when …" in the words the person asked with. Third person, one or two sentences.
  - **arguments:** whatever would change next time (a person, a period, a folder, a count), each with this chat's value, such as {"for": "Ravi", "period": "since the last status"}. Write them as $for and $period in the steps.
  - **instructions**, in Markdown, with these sections:
    - `## Steps`: only the path that worked, numbered, one action each, naming the tool. Leave out tools that failed or were refused. End with a step that checks the result against Output.
    - `## Rules`: each correction, as a plain rule, such as "Leave out newsletters."
    - `## Output`: the shape the person accepted: sections, order, length.
    - `## Avoid`: only what the person rejected in words. Leave it out if there's none.
  - Never put in dates, times, "every Friday", or ids of one email or task. Those belong to a routine or an argument.
  - **uses_tools:** the tools named in the steps.
- [ ] 6. Only a skill: tell the person in one sentence what it does and how to use it again, such as: "Ask for a weekly status, or type /writing-weekly-status." Stop.
- [ ] 7. A routine: take when it runs (or which mail) and where the result goes from the chat. If either is missing, ask for both in one ask_user with likely choices. Then hand it over with team_assign to {{agent.routines.handle}}, with this form as the objective and nothing else:

      Routine
      name: <short, such as Friday status to Ravi>
      skills: <the skill's name, or none>
      arguments: <name=value, …, or none>
      outcome: <what should be true after a run>
      trigger: <when, or which mail>
      deliver_to: <chat | today | draft to … | task | document | email to …>
      success_check: <something the app can check, such as: a draft to Ravi exists>
      avoid: <what not to do, or none>

  End your run.
- [ ] 8. Questions from it: answer from the chat. If you can't, ask the person with ask_user, passing its choices on unchanged, then answer with team_message.
- [ ] 9. Its report: check the routine with list_routines, then tell the person in a sentence that it was tried and is waiting in the card for them to keep it.
