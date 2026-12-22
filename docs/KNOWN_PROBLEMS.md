# Known problems

Problems found while testing on the real mailbox and model, and how we plan to solve each one. Remove a row once it's fixed and proven on the real account.

Last reviewed: 2026-11-18. See [implementation evidence and limits](EMAIL_AGENT_IMPLEMENTATION.md). Rows requiring real-account proof stay open.

## Chat answers

| Problem | What happens | How we'll solve it |
|---|---|---|
| Copied markup in answers on the company model (watching) | Some first answers showed `<untrusted>` and a stray `]` beside a source number: the smaller model copied the wrapper from its data and wrote markers as `[[task:12]]`. **Fixed 2026-12-02** (`citations.tidy`, tests in `test_chat_sources.py`). **Came back the same day** in a third form, `<matter:11>` in angle brackets (seen with Copy raw reply); our prompts never show it, so the model borrows the shape of the `<untrusted>` tags. Angle-bracket markers are now read as markers too. Watching for any other form | If it does: Copy raw reply (developer options) on that answer, and the pasted text becomes a test. Remove this row after a while with no reports |

## Security

| Problem | What happens | How we'll solve it |
|---|---|---|
| No login | Since 2026-12-22 only this computer can open the app. Started by hand with `-H 0.0.0.0` for testing, any machine on the network can use everything, including mail and agents | Add a login and HTTPS before offering it to other machines |
| New Beta Homes share the recovery key `admin` | First run no longer pauses to display a key. Anyone who copies a Beta Home can try the documented default and unlock its encrypted data | Before broader distribution, provision a unique key per Home or restore the setup key ceremony. Until then, replace the key in Settings before moving or sharing a Home |
| Secrets are in a plain file | A missing keyring blocked opening a Home on Linux, so the Home's key and sign-ins now go in `secrets.json`, readable only by this user but not encrypted. Anything running as this user can read them, and the database is only as safe as this file | Once things are stable, go back to the OS credential store, with a clear fallback when none exists, and move these secrets across |
| Folder-watch limit on Linux | If Linux runs out of file watches, opening a Home may fail with an error. Not reproduced | Catch it, and carry on without watching for file changes |

## Other machines

Real-account use has been on one Mac. Generic Windows installation and auto-update have also passed on a hosted runner. The remaining platform risks below need representative target-device checks.

| Problem | What happens | How we'll solve it |
|---|---|---|
| Non-UTC Windows scheduling is unreliable in existing builds | Builds before the timezone fix can fall back to UTC during OS timezone detection and reinterpret local wall time as UTC. Scheduled email agents and briefs may run at incorrect times. Earlier UTC-only CI missed this path | Fix `1299448` adds Windows zone detection, a launcher IANA `TZ` hint and offset-aware ticks. The corrected Beta 0.1.0 passed [non-UTC Windows tests, packaging and install/update validation](https://github.com/maheshyadav007/nexusai/actions/runs/41853092074); older installers retain this limitation. Confirm scheduled behavior on the target device. Inspect previously saved UTC schedules and re-save any whose intended timezone is local. Setting `TZ` alone is not a complete workaround for the old naive-clock bug |
| Updates of Beta 0.1.0 could fail with "uninstaller exit code 2" | The single-folder installer ran the previous uninstaller, which gave up when security scanning held any bundled file for more than a few seconds; uninstalling and reinstalling worked | Fixed by side-by-side installation ([SIDE_BY_SIDE_UPDATES.md](SIDE_BY_SIDE_UPDATES.md)); the update from 0.1.0 no longer runs the old uninstaller and converts the folder in place. Validated in [Windows run 42204820510](https://github.com/maheshyadav007/nexusai/actions/runs/42204820510). Confirm one real update on a laptop with company security software |
| Organization-device Windows acceptance is unverified | Generic hosted Windows CI passed installer build, installation, side-by-side A → B updates (including with a locked file), uninstall and conversion of Beta 0.1.0 with preserved test data; internal configuration and distribution are not yet proven | Follow the [Windows release guide](WINDOWS_RELEASE_GUIDE.md), then test the internal feed, A → B → C updates and real mail checks on a normal target laptop |
| Older systems can't install | `onnxruntime` has no build for Intel Macs or macOS before 14. `onnxruntime` and `sqlcipher3` need glibc 2.28 or newer on Linux, so RHEL or CentOS 7 and Ubuntu 18.04 fail. `cryptography` has no Windows on ARM build | Make meaning search an optional install, and check the system before setup |
| Company networks | Enterprise CA trust on target devices is not yet verified. The Beta uses the native OS certificate store for search-model downloads, download-host checks and model discovery; this does not establish trust behavior for every connector. `next build` downloads fonts from Google, so a blocked network can fail the build | Test the embedding download and model list with the organization's installed CA. Keep certificate/hostname verification enabled; audit remaining connector clients and ship fonts in the repo |
| Commands use the wrong shell | The agent is told the shell is `$SHELL`, but commands run in `zsh`, or `/bin/sh` if that's missing. On Ubuntu that's `dash`, so bash commands can fail | Run commands in the shell the agent is told about |
| Opening the app by IP address | Toasts and Copy now work over plain http. Browsers still don't grant notifications there | Add HTTPS |
| Memory limit on attachments | The attachment reader is capped at 2 GB of address space. Linux enforces this, and a Mac ignores it, so large files may fail only on Linux | Test on Linux, then raise the limit or change how it's measured |
| Moving a Home to another computer | The key stays behind in the app data folder or Keychain, so the Home asks for its recovery key, and model and connector sign-ins must be repeated. A new Beta Home opens with `admin` unless its key was replaced in Settings | Before moving it, replace or record the recovery key and expect to repeat model and connector sign-ins |
| Network and virtual drives | The check misses some types, such as `virtiofs`, `vboxsf`, `ceph` and WSL's `/mnt/c`, where the database can be slow or unreliable | Add them to the list, and warn on WSL mounts |
| Frontend and backend must share an account | The frontend reads the backend's token from the user's app data, and remembers it. A different user, or a reset, gives "Request refused" until it restarts | Read the token again after a refusal, and say what's wrong |
| Ports already in use | In development, other programs often use 4000, such as NoMachine, and the frontend's port is fixed. The desktop app no longer stops when its saved port is taken or reserved by Windows after a restart (seen 2026-11-19 on port 57165): it picks another between 20000 and 32000, outside the ranges Windows reserves, and logs it; only panel state, recent searches and theme reset | Development: add one setting for both ports, and a clear message when one is taken |
| Node runtime security updates | Development uses `.nvmrc` and package `engines`; desktop builds pin Node 22.23.4 in `desktop/toolchain.json` | Keep these aligned with Node security releases, then rerun frontend/build checks and Windows installer/update CI. Electron embeds a separate Node runtime and must be maintained through Electron updates. |

## Windows email-reliability validation

The expanded [Windows run in India Standard Time](https://github.com/maheshyadav007/nexusai/actions/runs/41831647703) passed 117 backend tests and failed the two checks below. All 119 passed locally. These are correctness checks, not performance benchmarks. The Beta branch corrects two test synchronization assumptions: persisted mail does not imply listener enqueue is finished, and the digest cursor is written before trigger completion. It also fixes the fake provider so an empty response remains empty. The original correctness assertions remain enabled; the final Windows gate below passed. No timezone cause was established. Earlier successful Windows installer/update runs used a smaller backend test selection, so they did not prove these checks.

| Check | Observed failure and why it matters | What to check before closing |
|---|---|---|
| `test_same_thread_new_message_discards_the_old_judgement` | A reply arrives while the agent is judging the original message. The test expected one completed triage turn after discarding the stale judgment, but counted two. We must verify that an outdated judgment cannot overwrite the current conversation's decision or produce duplicate work | Reproduce on Windows with the same test selection in UTC and a non-UTC zone. Trace message/decision versions, both turns and event delivery. Check that the fake-provider gate actually keeps the original response blocked until the reply is committed; its current 10-second wait can expire. Distinguish a stale write in product code from duplicate valid work or a test synchronization assumption before changing behavior |
| `test_empty_digest_does_not_advance_cursor_and_can_be_retried` | After retrying an empty digest, its progress marker existed while the trigger still read `running`; the assertion expected `done`. We must verify that recorded coverage and queue completion agree, so work is neither skipped nor left stuck | Trace the transaction/order that writes the digest cursor and completes the trigger. The test currently waits for the cursor, then immediately asserts completion; determine whether it observes a valid intermediate state or a product state-transition defect. Verify eventual completion and cursor correctness with deterministic synchronization rather than adding arbitrary sleeps |

The two email checks passed on Windows in [run 41850625879](https://github.com/maheshyadav007/nexusai/actions/runs/41850625879). That run stopped on a separate event-pruning test: live scheduler/listener work raced with its manual cursor edits. The test now serializes that controlled snapshot while preserving its deletion and unhandled-event assertions. The complete [Windows rerun 41853092074](https://github.com/maheshyadav007/nexusai/actions/runs/41853092074) then passed all 121 backend checks, the installed A-to-B update with preserved data, and separate Beta smoke at source `129833b`.

The automated release gate is closed by that green run. Keep the correctness checks enabled. These synchronization corrections changed test setup, not production mail behavior, and do not establish real-account quality or organization-device acceptance; test those before expanding the Beta rollout.

## POP3 and company servers

The app has connected to the real company servers, and the first feedback came from there. Most of the automated tests still use fake servers.

| Problem | What happens | How we'll solve it |
|---|---|---|
| Everything starts unread | POP3 has no read marks, so all downloaded history shows as unread | Offer "mark older mail as read" after the first download |
| Nothing syncs between devices | Read marks, flags, archiving and folders stay on this computer, and mail reaches the server's other clients as they left it | Use IMAP if the company turns it on. POP3 can't do this |
| Sent mail exists only here | The server keeps no Sent folder for POP3, so mail sent from other programs doesn't appear, and a lost Home loses this copy | Import a PST for older sent mail, and rely on Home backups |
| New mail takes up to a minute | POP3 can't announce mail, so the mailbox is checked every minute | Lower `check_every_seconds` if a minute is too slow |
| Other mail clients can clash | Servers lock a POP3 mailbox while it's open, so Outlook may fail during a check, and we wait and retry if it's the other way round | Check on the real server, and lengthen the gap if it happens |
| A server without `UIDL` can't sync | We use it to tell which mail is new, and every modern server has it. Without it, the app keeps retrying | Say so plainly if it's ever seen |
| A company certificate fails | Certificates are checked by default, and a private one fails with a message naming the setting | Set `NEXUSAI_MAIL_VERIFY_CERT=false` for now, then add the company's certificate |
| Replies from the company model aren't checked yet | Tool calls and thinking written as text are now read in more forms, but this was tested with made-up replies, not the real models. Replies that still can't be read are logged as `model_reply_not_a_tool_call` | Check on the company server with the thinking and non-thinking models, and add any new form they use |
| First reply from some thinking models | If the server's template opens the thinking tag itself, nothing marks the start, so that model's first reply shows its thinking as words. Its later replies are right until the app restarts | Remember this per model across restarts, if it's seen on the company server |
| Stopping during a rate limit wait | A run waiting for a free slot can take up to a minute to stop | Check for a stop while waiting |
| Password in the clear | SMTP on port 25 without TLS sends the password unencrypted if the server asks for one | Use TLS once the servers allow it |
| API key in a plain file | `.env` holds the model key unencrypted, though it isn't committed or passed to the agent's commands | Move it with the other secrets to the OS credential store |
| A proxy can catch internal addresses | With `HTTP_PROXY` set, calls to the model server go through the proxy, and may fail | List the server in `NO_PROXY` for now, then bypass the proxy for private addresses |

## Search

| Problem | What happens | How we'll solve it |
|---|---|---|
| Promotions can outrank real mail | `flight booking` puts marketing above the real Air India check-in email, because those promotions match the words better | Rank transactional mail (booking, receipt, confirmation) above marketing, using the headers and categories we already have |
| Duplicate documents | The same résumé is listed once for each email it was attached to | Group search results by the file's hash, show one row, and list the emails it came from |
| Password-protected attachments | 80 attachments can't be searched inside | Let the person enter a password once per sender and read them locally, without saving the password in plain text |
| Image attachments and scans | 50 attachments have no text, including the passport scan, so only their names can be found | Add local OCR, which was deliberately deferred |
| First search after a restart is slow | It takes about 7 seconds because the meaning model loads on first use | Load the model in the background when the app starts |
| Meaning search misses long questions | Long, sentence-like queries rarely stand out from unrelated mail. The agent now gets the closest matches, marked as possibly unrelated, and is told to use a few words | Measure this on real queries and tune the threshold. Re-run the agent, since this fix hasn't been tried with the real model |
| Agent search is expensive | Four questions used about 450K input tokens, roughly 70K to 160K each, because every step resends the conversation and full threads | Return shorter results, stop reading the work board on every turn, and trim old tool results from the conversation |

## Morning brief

| Problem | What happens | How we'll solve it |
|---|---|---|
| It ignores pending decisions | It can say "your plate is quiet" while 8 decisions wait on Today | Implemented: the brief now receives pending approvals, questions, mail suggestions and category proposals. Regression tested; confirm on the next real brief. |
| Learning only uses what's typed | It only learns from like, dislike and comments, and most days people give none | Implemented: actor/account/version-scoped opens, task outcomes, sends and explicit reactions are recorded. Read flags remain marked-read counts; ignored/inactive is not inferred dislike. Prompt preferences require approval. Validate usefulness with real user feedback. |
| Reactions apply to the whole brief | One bad line counts against all of it | Add a like and dislike for each item |
| A brief updated through Posty still includes what the feedback asked to leave out | Seen 2026-11-18 on the company setup. After "Tell it what to change", the person asked Posty to update the brief. The brief agent said it found the feedback and took it into account, yet the item was still in the brief. The feedback does reach every brief run, morning or handed over: "How they want the brief" and "The brief on Today now" (with "They said: …") are built the same way for both (`runtime.py` → `knowledge.layers_for`) | First confirm on that run: Agent channel → Tasks → the brief task → Open its run → View final prompt, and check both parts carry the comment. Suspects: `daily-prep.md` says "A reaction is about the brief it was given to, not this one", which a small model can read as "ignore it"; and Posty's hand-over objective can ask for things the feedback rules out. Then reword that rule so the newest request applies to this brief, pass the newest comment in the hand-over, and add a deterministic check that bullets matching a "leave out" request are named back to the agent before saving |
| The agent sometimes runs again and repeats work | Seen around the 2026-11-17/18 citation changes. One cause is confirmed and removed: a reply that cited nothing was sent back to "reply again", and once a report's evidence became citable, Posty read that as redoing the work and handed the brief over again, two or three times. That ask is gone; citing is now only the prompt's job, checked by tools such as `update_brief`. One path remains: `update_brief`'s "cites nothing" note comes back on every call with no once-per-run limit | Watch for repeated `update_brief` calls in one run. If seen, give the note once per run |
| New items in the brief during the day are chosen by code (IL-38) | `briefs.follow` adds a line for any matter waiting on the person and due soon, without the Brief agent | Code keeps updating and removing lines; new items go to a batched Brief agent run |
| The brief only sees waiting-on-you or high mail (IL-36) | `mail_agent.needs_them` cuts the plate before the Brief agent runs, so a preference can't add mail and noise the Mail agent marked high gets in | Give it all judged mail with reasons; corporate noise in its prompt |
| Topic preferences match the exact word (IL-31) | `personalization.layer` keeps a topic preference only if its word is in the task: "hiring" misses "recruitment" | Match by meaning with the semantic index |
| Feedback isn't consolidated | It keeps only the last 10 reactions, so older requests drop off | Mail review can propose evidence-backed scoped instructions for explicit approval; approved instructions persist with expiry/version/restore. Recent brief reactions remain bounded. Measure consolidation on real usage; no automatic permanent rule from one rating. |

## Needs you

| Problem | What happens | How we'll solve it |
|---|---|---|
| Old suggestion text can disagree with the counts | One card says "File 712 emails" while its reason says "These 718", because the reason was written before the model was told to leave counts to the app | The new prompt prevents this. Replace the old suggestions at the next inbox review, or decline them |
| Task and reminder for one item | Quip has both, made before the fix | The person declines one. Nothing else to do unless it comes back |

## Agents list

| Problem | What happens | How we'll solve it |
|---|---|---|
| Inbox review says "Hasn't run yet" | Its first run happened inside the Mail agent's chat, so it isn't counted | Implemented: Inbox review uses its own turn origin and timestamp, including shared-chat runs. Regression tested; confirm after the next real review. |
| Removed agents can vanish | A removed agent is only listed if it left a chat behind | Keep a small record when an agent is removed |

## Agent memory and tools (planned)

| Problem | What happens | How we'll solve it |
|---|---|---|
| Saving memory depends on the chat model | Posty is told to save facts and corrections in the same step ("Saving what you learn" in `system.md`), but a small model can still answer "I'll keep that in mind" without saving | Next iteration: a background memory review. When a chat has been quiet for a few minutes, one short run reads only the new messages and must call a single `save_memories` tool: what the person said directly is saved, "always/never" rules become preference proposals, duplicates are skipped with `kernel/textmatch.py`, and the chat shows "Memory updated" with a link to review. Triggered by idle time, not keywords, and resumable from a per-session cursor |
| Per-run token limits are off | `run_token_limits = false` in `defaults.toml`, so no run stops partway. Nothing bounds one runaway run except the daily cap, when set | Size limits to the work (a base plus an allowance per email or group) before turning them back on, and retry a stopped run once instead of marking its mail failed |
| Folded proposals unproven with real data | "For your decision" folds more than three memory notes or tasks into one row with Keep all / Add all; covered by typecheck only | Check on the real account after learning, and add a browser test with seeded proposals |

## Mail handling

| Problem | What happens | How we'll solve it |
|---|---|---|
| Mail agent judges one conversation per call | Kept on purpose, since each email gets the agent's full attention. On the real account it used about 5,170 input tokens per email, so reading 400 costs about 2M | Shorten the repeated instructions if the cost becomes a problem |
| Overlapping categories in different words | HR and HR feedback are caught by their shared word, without a model. HR and People team need the Inbox review to fold them, which hasn't been seen on company mail | Check after the next review on company mail |
| Priority can only follow categories | A category can be shown in the Priority inbox, but a server folder can't | Add it for server folders if it's wanted on IMAP. POP3 has none |
| Reply-all on a broadcast | It still prefills everyone, which could be thousands of people | Warn above a set number of recipients, and suggest replying to the sender only |
| Older threads keep old categories | For example, a Suki confirmation is still in Promotions and an Adobe thread in Updates | Offer a one-time pass over the person's own conversations, with the token cost shown first |
| Hourly check starts off | A new Home treats the Mail agent as "both", but its hourly schedule stays off until the settings are saved, so no hourly check runs | Startup already enables the hourly schedule for the default mode; added a new-Home regression test. Confirm after creating a real Home. |
| The real Home has no names list | 2026-12-11: `system/me.json` is missing and `prompts/personal/` is empty, so "names you" falls back to the first name in sent mail | Find why setup didn't save it; ask for names and team tags in Settings › You |
| Old notifications can't be muted | Muting a sender (NT-6) needs the sender saved with the notification; ones from before 2026-12-11 have none, so they show no Mute | Leave: new ones carry it |
| A link to a Settings part isn't pinned to the top | /settings?section=notifications lands with Notifications in view, part way down, while parts above it settle | Scroll once more after the page settles, if it bothers |
| Suggestions list is slow | It's the slowest query behind Today, at about 0.9 seconds | Cache the sender counts and refresh them when mail changes |

## Not yet proven on the real account

These pass with fake mail or a fake model, but haven't run for real. Each is finished once it has.

| What | How we'll prove it |
|---|---|
| Live mail through the new prompts | Watch the next real emails get judged, then check the results |
| A real sent mail flipping waiting and needs you, and the follow-up notice | Wait for the person's next real reply and follow-up date |
| Hourly check on the new prompt | Read its next run |
| A category suggested for the Priority inbox | On Gmail the Inbox review looked and found none worth it. Check on company mail, where more of it needs the person |
| `[PLM]`, `[Swarm]` and `[3GPP Briefing]` mail on the company server | Automated mail stays in its folder with no model call, and replies reach the agent. Check with real mail |
| Accepting a suggestion, including archiving on Gmail | The person accepts one, then we check the result on Gmail |
| `read_recipients` with the real model | Judge a real broadcast with the mail eval |
| Saving the Know you better answers | The person clicks Allow 3 on Today, then we check the prompts and the next judgements |
| Like, dislike and comments reaching the next brief | The person reacts to a brief, then we read the next one |
| Opening a search result with the results beside it | Open a result that's already been read, since opening unread mail marks it read on Gmail |
| A notice with an email open | Open a read email, fire a test reminder and measure its position |
| The whole app on Windows | Run it on a Windows machine |

## Test gaps

| Problem | What happens | How we'll solve it |
|---|---|---|
| Reminder test doesn't fire in the browser tests | Reminders never fired in that environment, and we didn't find out why. Notice position is checked with a question from an agent, and was measured once with real reminders | Find out why, then add a real reminder test |
| `test_the_brief_follows_its_matters_through_the_day_without_a_model` fails now and then | Seen once in a full run on 2026-11-27, passing on its own and in three runs of `test_matters.py`. Likely a race: the brief's run and the reply's judgement take replies from one scripted model, so which gets which can vary | Give each run its own scripted replies (by agent), or wait for the brief's run to end before delivering the reply |
| `test_finishing_one_asks_about_the_rest_and_remembers_what_was_kept` fails now and then | Seen once in a full run on 2026-11-28 (1 of 1,371), passing three times on its own. Not yet looked into; probably timing under the full suite's load, like the brief test above | Run it in a loop under load to find the race, then fix it |
| Five outdated browser tests fail on `main` and stop 39 more | They look for older screens or don't set the mode they need. All 292 pass with the versions on `claude/checks-055266` (2026-12-22) | Merge that branch's first commit, `461e12ec` |
| Two browser tests write into the person's own folder | `zz-picker.spec.ts` and `zz-signout.spec.ts` save their pictures to a fixed path in the main checkout's `output/model-effort-picker-mockup/`, whichever worktree runs them. An older `sign-out.png`, not in git, was lost this way on 2026-12-22 | Fixed in the same commit; until then, running the main suite overwrites both pictures |
| Test runs fill the disk | Below 5 GB free, three upload tests fail, because the app refuses files then. Test data in the system's temporary `pytest-of-…` folder had grown to 6.5 GB (2026-12-22) | Delete that folder when no test is running; consider keeping fewer runs (`tmp_path_retention_count`) |
| Mail eval is only a smoke test | The prompts were tuned on the same 27 emails, so 26 of 27 overstates quality | Add cases the prompts weren't tuned on, ideally reviewed real threads |


## Email audit follow-up

The 4 November reliability fixes and scoped prompt-feedback controls have deterministic regression coverage and synthetic browser verification; see [the implementation record](EMAIL_AGENT_IMPLEMENTATION.md). Real incoming/sent mail, company-provider tool parsing, real brief coverage and preference usefulness still need observation on the real account. No broad mailbox re-triage was used as a test.

Remaining limits: item-level brief ratings, observed draft-edit style learning, retention/pruning controls for the interaction ledger, full conflict adjudication, provider-specific quality/latency budgets, multilingual mail evaluation, and a Home-specific remembered-chat reset are not completed here. Sender scope currently matches an address present in supplied conversation context; it is not an authenticated current-sender identity policy. Whole-brief ratings do not validate every sentence.
