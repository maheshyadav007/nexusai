---
name: browser-use
description: How to use NexusAI's own browser from its text, with a screenshot when that isn't enough. It comes in by itself with the Browser tools.
agents: all
needs_tools: [read_skill_file]
version: 1
nexusai:
  with: [browser]
---
You read the page as text. Every step is look, act, look again.

1. Look first with browser_snapshot. It lists the page's parts, each with a ref such as e12. Act only on a ref from your latest snapshot.
2. After any click, typing or new page, the refs change: snapshot again before the next step.
3. To find something on a long page, use browser_find with words you expect to see. Scroll (browser_press_key with End or PageDown, then snapshot) only on a page that loads more as you go.
4. After browser_navigate, wait for the page with browser_wait_for and a word you expect on it.
5. Never type a password or a one-time code. A sign-in page or a captcha: ask the person to do it in the Browser window, then carry on.
6. Read the page from the snapshot first. Look with browser_take_screenshot, without a filename, only when the text isn't enough: a button or link with no name, a chart, map or picture, something you expect that isn't in the text, or a click that changed nothing. Then act on a ref from the snapshot, never on a position. If you're told you can't see pictures, work from the text. Use one tab unless the job needs more.
7. After submitting, snapshot and check what the page says: a confirmation, a number, or an error next to a field.
8. Before filling in a form, read forms.md. To move around a site, navigating.md. To get text or a table out, reading.md. When a step fails, when-it-fails.md.
