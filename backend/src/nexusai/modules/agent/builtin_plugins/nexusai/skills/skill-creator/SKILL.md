---
name: skill-creator
description: Turns what worked in this chat into a skill, so the job is done the same way next time. Use when the person picks /save-as-skill, or says "save this as a skill", "keep how you did it", "remember how to do this", or "make a skill".
agents: [session]
needs_tools: [read_chat_steps, list_skills, save_skill]
version: 1
---
# Saving what worked as a skill

A skill keeps how a job is done. The person's corrections are what makes it theirs, so every one of them must end up in it. Work from what the chat did, not from memory.

- [ ] 1. Call read_chat_steps.
- [ ] 2. Pick the goal.
  - One goal: use it.
  - More than one: ask with ask_user which to save, offering each goal, the latest first.
- [ ] 3. Check it's worth a skill. read_chat_steps says "make a skill" or "too simple for a skill". When it's too simple, tell the person in a sentence that this needs no skill, and stop.
- [ ] 4. Call list_skills. If one of theirs already does this job, write the new one with the same name, keeping what it had and adding the new corrections.
- [ ] 5. Write the skill and call save_skill:
  - **name:** the job in gerund form, lowercase with dashes, such as `writing-weekly-status`. Name the job, not the occasion: not `ravi-friday`.
  - **description:** what it does, then "Use when …" in the words the person asked with. Third person, one or two sentences.
  - **instructions**, in Markdown, with these sections:
    - `## Inputs`: whatever would change next time (a person, a period, a folder, a project, a count), one line each, with this chat's value as the default. For example: "- For: who it's for. Default: Ravi."
    - `## Steps`: only the path that worked, numbered, one action each, naming the tool. Leave out tools that failed or were refused. End with a step that checks the result against Output.
    - `## Rules`: each correction, as a plain rule, such as "Leave out newsletters."
    - `## Output`: the shape the person accepted: sections, order, length.
    - `## Avoid`: only what the person rejected in words. Leave it out if there's none.
  - Never put in dates, times, "every Friday", or ids of one email or task. Those change, so they're inputs or nothing.
  - **uses_tools:** the tools named in the steps.
- [ ] 6. When it's saved, tell the person in one sentence what it does and how to use it again, such as: "Ask for a weekly status, or type /writing-weekly-status."
