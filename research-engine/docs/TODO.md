# Research engine: to do

Open items, newest first. Each says where it came from.

## Later: topic drift (noted 2026-12-04)

5 of 33 directions in real run 2 (7 of 64 in run 1) were off the book's goal, mostly late in a
cycle, when probes propose sibling threads. Not a concern at this size. When it matters:
admission also checks a proposal's relevance to the book's goal, not only its novelty against
other directions. See [runs/2026-12-04-kv-cache.md](runs/2026-12-04-kv-cache.md).

## Later: experiments as a task kind (noted 2026-12-04)

Today a question only an experiment can settle ends with what the sources show and "what to
test and how" in the summary. Once the loop is stable: an `experiment` task (or artifact) that
writes the test plan properly: setup, baselines, metrics, expected outcome.

## Maybe: arXiv across processes (noted 2026-12-04)

Backoff now handles rate limits per process. If several processes of one Home still trip
arXiv's limit, add one rate gate they share (a lock file with the last call's time) and a cache
of answers (a search or a paper fetched once).
