# When a Windows step fails

- The element isn't in the Snapshot: it may be off screen (scrolling.md), in another window (App to switch), or the app is still opening (WaitFor, then Snapshot).
- A Click did nothing: Snapshot again; the window may have moved or a dialog may be on top. Try the keyboard way (Tab to it, then Enter).
- CONTROL_DENIED: the person said no. Stop and say what you were about to do.
- USER_CONTROL: the person is using the computer. Wait, try once more, then ask.
- A PowerShell recipe says "access denied" or needs an administrator: don't try to get around it. Say so, and offer the Settings page instead.
- The same step fails twice: try another way once, then stop and say where it stopped and what the window showed.
