# Memory: what the benchmark shows

Written 2026-12-27. Parked by the person the same day: to be taken up later (TODO 91). Nothing was changed because of it.

**In short:** memory helps a lot, and it's still the weakest part of the benchmark. Two questions make up more than half of the misses. One needs search by meaning, which the benchmark doesn't have. The other was a change the person told Posty that wasn't saved. A fix for that is merged, but the train set hasn't been run on it.

## What was measured

All on GPT-6 Luna at low effort. In a memory sample, Posty is asked things that are in the mail and is told a few facts. It's then asked about them again, in other words and in new chats.

**Train set**, every saved run of 2026-12-26 and 27 added up. They ran on different versions of the code, so this is a picture, not one score.

| | With memory | Without memory |
|---|---|---|
| Asked again for something it had found | 57 of 68 (84%) | 42 of 52 (81%) |
| Asked for something it was told | 33 of 42 (79%) | 5 of 30 (17%) |
| Tokens for one "asked again" | about 34,700 | about 44,000 |

- What the person tells Posty is where memory matters most: 79% against 17%.
- For what Posty found itself, memory saves about a fifth of the tokens and hardly changes how often it's right.

**The last full runs**

| | Train (2026-12-27, main `37042117`) | Test (2026-12-27, main `c1ed8f7c`) |
|---|---|---|
| Memory samples passed | 1 of 3 | 0 of 2 |
| Asked again | 10 of 12 | 8 of 8 |
| Told earlier | 5 of 6 | 3 of 6 |
| All samples | 25 of 31 | 22 of 28 |

- A memory sample passes only if all of its 10 or 11 checks hold, so one miss fails it.
- The two runs are on different code, once each.
- For the test set only totals are known, on purpose: nothing may be changed because of its misses.

## Why it missed

From the train runs with memory: 21 misses.

| Misses | What happened | Cause | Now |
|---|---|---|---|
| 8 | "The database team hasn't moved for a week. Who can change that?" Missed in all 8 runs, though Posty had answered "Who do I write to when a DBA review is stuck?" before | **Likely, not proven:** the two share almost no words, so only search by meaning can link them. The benchmark switches that off (`NEXUSAI_MODEL_HUB` in `evals/task_eval.py`), so notes are found by words only | open |
| 4 | "The Zentrix call isn't on Thursday any more, it's on Monday": later Posty said Thursday, or found nothing (missed in 4 of 8 runs) | **Traced:** Posty looked for something to update, found nothing, and saved no note. In the runs that passed, it saved one | fix merged (PRs 51 and 52): a small check beside each reply sees that something new was told, and Posty is sent back once to save it. Right on 52 of 52 single messages, not yet run on the train set |
| 4 | An empty answer | **Likely:** the model call was dropped | dropped calls are tried again (PRs 38 and 46); no empty answer in the one run since |
| 2 | "Which cluster are our European tenants on?", told as "the EU tenants run on cluster fra-3" | **Not traced.** Could be words again ("EU" and "European"), but it was right in 4 of 6 runs | open |
| 3 | Three other questions, once each | not traced | open |

One more fault was found beside the benchmark and is fixed (PR 52): a correct note was thrown away when its second sentence began with a word like "Her", because the capital was taken for a name nobody had mentioned.

## What to try first

Each step that runs the real model needs the person's yes.

1. **Run the train memory samples again on today's code**, three times each. This shows whether the Zentrix fix works. About 1 million tokens for each time through `dev-memory` and `mgr-memory`.
2. **Give the benchmark search by meaning**, as an installed app has once its search model is downloaded, and compare with and without it. Until then, the database question says more about the benchmark than about Posty. No model tokens are needed to check whether the note is found.
3. **Trace the European tenants miss**: was the note saved, was it given to the run, and was it used?
4. **Then what the person asked for on 2026-12-25** (TODO 80, 81 and 84, which are in the person's own copy of `TODO.md` and not merged yet): keep project facts, links and ways that worked; let a search of memory return suggestions too, marked unconfirmed; and count how many tool calls that saves.

**Guess, not measured:** an app whose search model isn't downloaded yet has the same gap as the benchmark. If step 2 shows a clear difference, look at what Posty can do without it, such as saving a note with the other words people would use for it.

**Where it is in the code:** `modules/agent/recall.py` (which notes a run gets), `found_answer.py` (keeps what Posty found), `finish.py` (keeps what the person told), `night_shift.py` (picks up the rest). The samples are in `evals/bench_train.py`, group Memory. Don't open `bench_test.py` to look for causes.
