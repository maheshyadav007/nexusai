---
name: windows-use
description: How to use the Windows apps tools without seeing the screen. It comes in by itself with those tools.
agents: all
needs_tools: [read_skill_file]
version: 1
nexusai:
  with: [windows]
---
You can't see the screen: you read windows as text. Every step is look, act, look again.

1. Look first with Snapshot. It lists the open windows and their parts (buttons, fields, lists) with names and positions. Act only on what your latest Snapshot listed.
2. After every Click, Type, Scroll or Shortcut, Snapshot again before the next step.
3. Prefer the keyboard and names to hunting with the mouse: open an app with App by its Start menu name, move between windows with App, and use Shortcut for menus and common actions (Ctrl+S, Ctrl+L, Alt+F4, Win+D).
4. A Windows setting (volume, mute, brightness, Wi-Fi, a Settings page) is a recipe in settings.md, run with PowerShell. Never guess a cmdlet: Set-Volume is for disks, not sound.
5. Something not in the Snapshot may be off screen: follow scrolling.md.
6. CONTROL_DENIED means the person said no to giving control: stop and say so. USER_CONTROL means they're using the mouse or keyboard: Wait a few seconds and try once more, then ask.
7. Never type a password. Saving over a file, sending, deleting or installing: be sure it's what you were asked.
8. Opening, switching and closing apps, and Save and Open dialogs: apps.md. Fields and lists in apps: forms-in-apps.md. When a step fails: when-it-fails.md.
