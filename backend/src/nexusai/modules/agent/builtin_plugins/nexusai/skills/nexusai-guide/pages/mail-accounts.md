---
title: Mail accounts and sync
description: Connecting mail, how new and older mail come down, catching up, and PST archives.
---
# Mail accounts and sync

## Connecting

- Mail is connected in setup, or later under Settings › Mail › Email › Email. It needs only the server's name (or the email address), the username and the password; the rest is worked out, with details to change it.
- Gmail needs a Google App Password, not the normal password.
- A company install has its mail server set already, so the person gives only their username and password. Company mail may be POP3: read marks, flags, filing and sent mail are then kept on this computer.
- Connecting tries the sign-in first and says how many emails are on the server, then asks how many of the newest to bring down.

## How mail comes down

- New mail always comes down. It's checked at least every minute, and at once when the server says new mail arrived.
- Older mail comes down in the background, newest first, up to the number chosen. More can be brought down any time ("Get more", or `run_app_command` with `mail.history.more`).
- **Pause** holds everything, new mail included. **Stop** ends the older mail while new mail keeps coming. Both are in Back office › Overview and the Routines page, and last across restarts.
- Every server folder syncs, Gmail labels included. An email in several folders is kept once.
- Mail that came while NexusAI was closed is handled like mail arriving live: the rules first, then the {{agent.mail.name}} judges each email on its own.
- The desktop app opens when the computer starts, minimized, so mail is caught up before the person looks. Settings › This computer turns that off.

## When it doesn't connect

- After a refused sign-in, mail tries to sign in again by itself.
- When it needs the person (a changed password, an expired app password), the island in the top bar turns red with Fix, and Back office › Overview says what's wrong. Fix opens the place to put it right.
- Don't ask the person for their password in the chat. They type it in the account's own form.

## PST archives

- Old mail in an Outlook `.pst` file can be imported. Nothing is judged by the AI; the person's rules file it, and it shows in Archive and search.
- Agents use `search_pst_files` (finds them where Outlook keeps them, in Documents, Desktop and Downloads, or the whole computer, and says which are already imported), `import_pst` (imports one by its path, in the background) and `list_pst_imports` (how each is going).
- An import can be paused, resumed and stopped from the island or "What's running"; a stopped one keeps what it read. Pause, resume and restart are also `run_app_command` commands: `pst.pause`, `pst.resume`, `pst.restart`.
- An import that's been quiet for two minutes shows as "Not moving", with what it was doing. The usual causes: the file is still downloading from OneDrive, or it's open in Outlook. Try again carries on from where it stopped.
