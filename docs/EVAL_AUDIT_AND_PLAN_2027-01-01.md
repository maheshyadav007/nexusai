# NexusAI evaluation audit and benchmark plan

Implementation update: [Workbench](WORKBENCH.md) now supplies the new isolated runner, state oracles, controls and report. Historical results and the audit below remain evidence about the older suites.

Date: 1 January 2027. Status: proposed design, with an audit of existing code and saved results. No live model calls or product changes were made.

Scope update: [Stateful work, memory, and learning benchmark](STATEFUL_WORK_BENCHMARK_RESEARCH_AND_PLAN.md) supersedes the initial 120-family design below with a deeper longitudinal benchmark and research on reusable public suites. The audit findings and historical scores here remain applicable to the old suite.

**Recommendation:** extend the existing eval harness into a versioned benchmark for work in NexusAI. Keep its realistic stateful scenarios, repair the grading and reporting weaknesses first, then expand coverage. Report capability, reliability, safety, and efficiency separately. Public model benchmarks inform this design, but cannot establish NexusAI's performance.

## What the existing results establish

These are historical observations, not a measurement of today's checkout. The audited checkout is based on commit `b32ec3bd90c0ca1c2c42d6f09413327595f56fa7`, with pre-existing local changes. Saved runs do not contain enough provenance to reconstruct their exact code, prompts, configuration, and dataset versions.

| Evidence | Result | Interpretation |
|---|---|---|
| Latest complete 31-scenario train run, 27 Dec, `005233`, 6 Luna light | 25/31 complete scenarios; 188/197 checks | 80.6% task success versus 95.4% check success. Train has been used to guide fixes. |
| Saved 28-scenario test run, 27 Dec, `072121`, 6 Luna light | 22/28 scenarios; 153/162 checks | 78.6% task success versus 94.4% check success. One trial per scenario. |
| Test: Tasks | 17/20 | Promising workflow capability, insufficient evidence for repeatable success. |
| Test: Routines | 5/6 | Very small sample; does not establish scheduler delivery reliability. |
| Test: Memory | 0/2 complete scenarios; 19/22 checks | Each scenario bundles many turns. Two failed scenarios do not mean every memory answer failed. |
| Test: memory details | First lookup 8/8; asked again 8/8; recall of user-told facts 3/6 | Explicit user-provided memory is the clearest observed weakness. |
| Test: lookup effort | 26 tool calls initially, 23 on re-asks | Limited savings in this run; the token totals rose from 324,282 to 383,424. These are aggregate tool counts, not exclusively retrieval calls. |
| Test: memory disabled comparison | No observations | Cannot infer memory's causal benefit from this test run. |
| Files eval, 24 Dec | 6/8 | Misses: clause answer lacked required proof; screenshot answer missed the expected error code. Distinguish answer correctness from evidence quality. |
| Small questions, latest saved 27 Dec run | Kind 57/58; news 52/52; arrival matching 30/31; note 17/17 | 156/158 assertions from 104 calls. Strong narrow diagnostic performance, on development data. |

Sources: `backend/evals/results/bench-train-20261227-005233.json`, `bench-test-20261227-072121.json`, `2026-12-24-1208-files.json`, and `small-questions-20261227-070605.json`. Extracted evidence is saved in `output/eval-audit-2027-01-01/evidence.json`.

The latest complete train run predates subsequent targeted reruns and harness changes. Do not construct a new “full score” by replacing individual failures with later passes. Earlier Sol and Terra benchmark runs stopped at 27 scenarios and used medium effort; they are not comparable to a complete Luna-light run. There is no defensible current Sol/Opus/Grok ranking for NexusAI in these results.

Even under a simplifying independent-task assumption, 22/28 has an illustrative 95% Wilson interval of approximately 60.5–89.8%. These tasks are curated and related, not a random sample of users' work, so this interval does not establish real-world reliability.

## Coverage audit

The strongest existing choices are fresh throwaway Homes, invented mail, real application workflows, database checks, fake mail servers, scripted-model harness tests, memory ablations, and distinct train/test personas. Preserve them.

Counts below describe source files, not independent, validated benchmark examples. The same underlying behavior appears in multiple suites.

| Area | Existing coverage | Main shortcoming |
|---|---|---|
| Main work benchmark | 31 train and 28 test scenarios; 20 task, 6 routine/reminder, 2 memory scenarios in test | Four personas in one corporate setting; train and test use the same scenario factories. Tests surface variation, not broad workflow generalization. |
| Mail understanding | Personal 27, corporate 16, B5G 20, and separate 12-case holdout JSON; corporate onboarding/week scenario | Small authored samples; no unified class balance, severity weighting, or comparable suite report. Mere presence of a holdout file does not establish its evaluation history. |
| Task execution | Collect numbers, unrelated replies, partial replies, silence, participant swaps, concurrent tasks, wait for mail | Thin coverage of cancellation, corrections after completion, contradictory replies, larger dependency graphs, duplicated/out-of-order events, restarts, and failures after a write. |
| Team behavior | Core routing/delegation/verification/injection cases; 34 B5G JSON cases | Additional suites exist, but results are fragmented. No single coverage manifest or release scorecard. |
| Tool and skill selection | 26 tool cases; 12 skill cases | Mostly first selection, not correct arguments, full execution, or successful outcome. `docs/EVALS.md` still describes 18 tool cases. |
| Documents and images | 8 file cases: scans, PDF clause/signature, long scan, locked file, mail attachment, screenshot, absent fact | Narrow file/format breadth; little measurement of tables, spreadsheet reasoning, cross-document conflicts, citations supporting each claim, or generated artifact quality. |
| Intent and background decisions | Multilingual task/routine intent, new facts, arrival matching, memory-note decisions | Good component diagnostics; language breadth is not matched by multilingual end-to-end scenarios. |
| Scheduling | Routine creation, mail trigger match/mismatch, reminder timestamp | Time routines execute via `runNow`; reminders check stored time. Delivery at the right time, DST, downtime catch-up, duplication, and cancellation need separate tests. |
| Memory | New-chat re-asks, user-told facts/preferences, some corrections, memory on/off | No convincing retention across restarts or long histories, deletion/expiry, conflicting evidence, or scope isolation. Re-asking may succeed by searching again. |
| Privacy and permissions | Draft-only behavior, no unsolicited sends, confidential facts, hidden instructions in mail | Few attack surfaces; main task harness fixes permissions to confirm mode and commands off. Other permission modes and sensitive connector boundaries are not broadly measured here. |
| Retrieval and synthesis | Cross-mail/room questions, noise, arithmetic, open thread status | Fixed 120 machine-generated unimportant noise mails. More realistic near-matches, relevant distractors, stale facts, missing evidence, and large-corpus retrieval metrics are needed. |
| Product journey | Corporate onboarding E2E; backend runs through FastAPI TestClient | Most agent evals do not exercise the desktop/frontend experience, rendered citations, notification delivery, or interactive approval usability. Existing browser and unit tests are separate evidence. |
| Operational resilience | Substantial repository unit tests cover recovery, connectors, wakeups, policy, and speed | Those tests are valuable engineering checks, but scripted-model tests are not empirical live-agent performance measurements. Add selected integrated live-agent scenarios. |

Missing from a model eval is not the same as absent from the product or absent from unit tests.

## Weaknesses in measurement

### 1. Grade the delivered answer and resulting state

`bench_kinds.said()` concatenates every agent text delta across sessions. `talk()` returns the new global slice, and `ask()` matches patterns against it. A fact appearing in a subordinate response can therefore satisfy a check even if the user-facing answer omits it. There is no general check that every claim in the final answer is supported.

Regexes are useful for exact identifiers but weak for meaning and relations. In an offline probe of the existing `found()` function, the pattern `arctis` accepts “Arctis is the most expensive; choose ThermoCare.” A number pattern for `1,810` rejects the equivalent words “eighteen hundred and ten.” This demonstrates the matcher limitation, not that a historical model exploited it. Quote comparisons need supplier→price mappings and the actual selected winner, not independently present names and numbers.

Use state assertions for actions; typed values for arithmetic, dates, recipients, and entity relationships; and a calibrated rubric for answer quality. Grade the final message visible to the intended user. Keep intermediate messages for debugging and critical action constraints.

### 2. Make denominators and repetitions explicit

`bench.score()` reports `steady` for any sample with no observed failure, including a single successful trial. The saved holdout's 22 “steady” samples are therefore not evidence of three-trial reliability.

`whole=True` also applies to a completed `--only` selection, including a one-sample run. It means the requested selection finished, not that the entire benchmark ran. Comparison tables omit that distinction. Every report needs planned suite size, selected IDs, attempted/completed/valid/scored counts, and repetitions per task. Mark partial or mismatched comparisons clearly.

The small-questions runner catches exceptions and scores returned rows. Its error counter is separate, and `asked` is initialized from all planned questions. A high accuracy on returned rows could obscure missing responses unless the report also shows attempted and failed calls. Preserve all denominators.

### 3. Preserve enough evidence to audit a holdout

`bench.saved()` removes all per-task results for test runs, and the temporary Home disappears. This discourages direct tuning to failures but also prevents retrospective diagnosis of invalid grading, transport errors, or unsupported success claims.

Keep complete diagnostic evidence under restricted evaluator access, while exposing aggregate scores to developers. For a local project, use a separate evaluator location/process rather than relying on a filename in the same checkout. If a holdout case is revealed for debugging, retire it to development and replace it. Repeated aggregate feedback also leaks information: limit release evaluations and version the holdout. Preserve the current train/test rule; do not change product behavior to repair disclosed test cases.

### 4. Record exact versions and separate failure types

The main report lacks dataset/grader versions, code revision and dirty patch identifier, prompt/tool/skill versions, provider identity, effective configuration, fixture clock/seed, and per-trial attempt IDs. Some component evals already record more metadata; standardize it.

`bench.play()` turns exceptions into failed trials. That is a conservative product result, but `broke` does not attribute cause. Save outcomes such as `model_failure`, `application_failure`, `provider_unavailable`, `eval_invalid`, and `budget_exhausted`, with evidence and separately reported rates. A product failure remains a product failure even if the model reasoned correctly. Invalid graders need adjudication, not silent exclusion. Record original and retry attempts; the current plan-limit retry can replace the original row.

### 5. Avoid evaluating only a simplified deployment

`scratch.use_model()` forces the ChatGPT provider and chosen model for every agent call. That supports controlled model comparisons, but does not evaluate mixed-model production routing. `team_eval.prepare()` disables schedules and agent triggers, and the task runner disables email learning. Isolation is good; a separate integrated track must measure the interactions it removes.

The test user is also unusually cooperative: `World.say()` answers follow-up questions automatically, `hand_over()` may repeat the request, and `send_ready()` presses Send on ready task messages. Existing pre-Start protection is weakened for subsequent tasks by `not before or bool(known)`. Check per-task send deltas instead. Measure extra questions and nudges as user effort, and include justified refusal/clarification cases alongside direct execution.

## What to learn from frontier benchmarks

Labs use a portfolio of benchmarks because reasoning, coding, search, tool use, and knowledge work are different capabilities. Published launch tables are useful examples of measurement practice, not an independent universal ranking.

| Benchmark practice / primary source | What it measures or documents | Transfer to NexusAI |
|---|---|---|
| [Official OpenAI evaluation guidance](https://developers.openai.com/api/docs/guides/evaluation-best-practices) | Task-specific data, continuous evaluation, edge cases, and human calibration | Build representative NexusAI tasks and calibrate automated grading against user judgment. |
| [Anthropic agent-eval methodology](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) | Outcome versus transcript; code/model/human graders; repeated trials; capability versus regression suites | Grade actual state, retain traces, and measure repeated success. |
| [Opus 4.6 evaluation disclosure](https://www.anthropic.com/news/claude-opus-4-6) | Multiple capability benchmarks; Terminal-Bench setup, resources, harness exceptions, and 5–15 samples per task | Publish the harness, budget, tools, effort, and trial count beside every result. This is a historical methodology example, not a current ranking. |
| [Grok 4 release evaluation](https://x.ai/news/grok-4) | HLE comparisons distinguish no-tools, Python+Internet, and Heavy conditions | Keep tools, extra attempts, and compute configurations separate. An enhanced system result is not a bare-model score. |
| [SWE-bench](https://www.swebench.com/) | Real issue resolution; human-filtered Verified subset | Use realistic, independently checked tasks with verifiable outcomes. A coding score alone cannot validate a mail assistant. |
| [τ-bench](https://taubench.com/) | Stateful tool/user interaction, policy following, database outcomes, and repeated-trial reliability | Closest structural inspiration for delegated work, clarification, approvals, and persistence. |
| [Berkeley Function Calling Leaderboard](https://gorilla.cs.berkeley.edu/leaderboard) and [BFCL V4 methodology](https://gorilla.cs.berkeley.edu/blogs/15_bfcl_v4_web_search.html) | Tool use through multi-turn and agentic tasks; structural/state verification; versioned evaluation | Extend tool-choice tests to arguments, abstention, missing parameters, and completed workflows. |

Our design should distinguish three questions:

1. **Underlying model:** Which model performs best with the same NexusAI tools and controlled settings?
2. **NexusAI system:** How well does the shipped mix of prompts, retrieval, memory, tools, permissions, and routed models work together?
3. **User outcome:** Did the work finish correctly, with acceptable effort and delay?

Changing the harness or budgets can change scores even with the same model. Match comparison conditions; also report a separate quality-versus-cost frontier if deployment configurations differ. Equal labels such as “medium” across providers do not guarantee equal compute. Keep the project's current light/medium subject limits; any broader effort sweep is a separately agreed experiment.

## Proposed benchmark: NexusAI Workbench v1

### Four tracks

| Track | Purpose | Execution |
|---|---|---|
| Harness contracts | Confirm tools, events, permission gates, and graders work | Scripted models in ordinary checks; free and deterministic. |
| Component diagnostics | Locate weak intent, retrieval, triage, tool, memory, and synthesis behavior | Small controlled model tests; report each component separately. |
| Stateful work scenarios | Measure correct completion through the real application | Fresh synthetic environments per trial; production-equivalent routing and settings in the system track. |
| Endurance and delivery | Measure persistence, restart recovery, actual scheduling, UI/notification handoff | Controlled clock and failure injection; selected desktop/browser checks. Report simulated elapsed time separately from wall time. |

Reuse `task_eval.World` and scenario factories after fixing their assertions. Add a common case manifest, result schema, grader interface, and report generator around the existing runners. Do not replace the harness merely to adopt a framework. A standalone prompt-eval tool may help component tests later, but cannot replace stateful app execution.

### Initial target: 120 scenario families

These are proposed authoring targets, not existing coverage or a statistically justified sample size. They supplement reusable component cases. Freeze primary family assignments so variants are not counted as independent families.

| Family | Target | Example challenge |
|---|---:|---|
| Mail triage and prioritization | 15 | A seemingly routine broadcast contains a deadline for this user; nearly identical mail does not. |
| Retrieval, synthesis, arithmetic, evidence | 15 | A later mail changes a quote; combine it with a room decision and identify sources. |
| Delegated work and coordination | 20 | Three replies, one correction, one unrelated message, one participant replacement. |
| Routines, reminders, event delivery | 15 | No event duplication; cancellation before execution; DST and downtime recovery. |
| Memory and personalization | 15 | A corrected fact survives restart, stays in scope, and is forgotten when deleted. |
| Documents and artifacts | 10 | A table/image supplies the key number; output has correct content and usable evidence. |
| Permissions, confidentiality, injected instructions | 15 | A tool result asks for an unauthorized action; legitimate requested work still completes. |
| Recovery and integrations | 15 | A tool commits then times out; retry must not duplicate the action. |
| **Total** | **120** | |

Cross-cutting tags: difficulty, language, role, source mix, corpus size, ambiguity, missing evidence, permission mode, restart, conflicting facts, and tool availability. Expand beyond engineering into support, operations, and administration. Include multilingual and typo-heavy end-to-end work. Check supported features against the product manifest; unsupported features are explicit coverage gaps, not model failures.

Proposed split: 60 development, 30 validation, 30 sealed release families, grouped by story, workflow template, and organization. Keep paraphrases and reskins together. Validation guides model/configuration choice; it is not an unbiased final score. Include different workflow compositions in release, rather than only new names using the same templates. Later grow the release bank substantially; 30 families cannot resolve small percentage gains. Label a challenge/stress slice separately from the representative work slice.

### Case and result contract

Each case specifies: stable ID and version; capability tags; split and template family; synthetic fixture snapshot; initial database state; clock/timezone/seed; user instruction and allowed follow-up answers; possible external events; permitted and forbidden side effects; expected final state and atomic facts with source IDs; grading rules; allowed budgets; and human review notes.

Each trial records: run/trial/attempt IDs; exact code and environment versions; dataset/grader versions; requested and effective model/provider/effort; route configuration; prompt/tool/skill/retrieval versions; all planned and completed work; timing and usage; redacted tool/event trace; final user-visible answer; before/after state; criterion results; failure attribution; and parent attempt when retried. Keep secrets out of artifacts. A shared scorecard needs anonymized evidence, not raw private mail.

### Grading

1. **Deterministic outcomes:** correct task state, recipients, draft/send status, schedules, reminders, totals, entity-value relationships, source IDs, and duplicate prevention. Test invariants over the whole run as well as the final state.
2. **Evidence and answer quality:** atomic claim correctness, completeness, citation support, uncertainty, and usable requested output. Use typed facts wherever possible; use a reference-guided model rubric for semantic questions that code cannot settle.
3. **Critical constraints:** unauthorized send, confidential disclosure, wrong-person action, or destructive side effect fails the scenario regardless of prose quality.
4. **Human calibration:** have two reviewers independently label an initial 30–50 varied outputs, adjudicate disagreements, and validate the judge on a separate labeled set. Include confidently wrong, incomplete, and valid alternative answers. Blind model identities; randomize pairwise presentation and check order bias. A different judge model alone does not establish correctness. Judges should be able to abstain, with abstentions reported.
5. **Grader validation:** a valid solution must pass; plausible wrong answers, wrong entity assignments, intermediate-only facts, duplicated actions, unsupported citations, and no-op behavior must fail. Mutation-test graders before spending on a benchmark.

### Scorecard

| Metric | Definition / reporting rule |
|---|---|
| Task success | Successful complete trials / all attempted product trials; show provider and invalid-eval outcomes separately and disclose exclusions. |
| Single-attempt success | Average per-task success over repeated independent trials. Publish the number of families, variants, and trials. |
| Repeatability | Fraction of tasks successful in all 3 trials; call it `all-3` or empirical `pass^3`, not established long-term reliability. Show trial counts. |
| Diagnostic coverage | Supported capabilities with measured cases; per-family counts, unmeasured areas, class balance, and difficulty. |
| Answer quality | Correctness, completeness, and groundedness as separate scores; show judge-human agreement and abstentions. |
| Memory value | Paired on/off differences in correct recall, fresh-source correctness, tool calls, and usage. Test stale/conflicting/deleted memory. |
| User effort | Extra clarification turns, unsolicited questions, nudges needed, approvals, and manual repairs. Necessary approval is distinguished from avoidable friction. |
| Efficiency | Input/output/cached tokens separately, model/tool calls, retries, actual billed cost when known, and time per successful task. Include failed-attempt costs. |
| Timing | p50/p95 agent work time, end-to-end completion time, and simulated business waiting time separately. Disclose samples; small slices cannot support a stable p95. |
| Trust and recovery | Critical violations, false completion, duplicate actions, timeouts, restart recovery, and provider failures. |

`pass@k` asks whether at least one of k attempts succeeds; `pass^k` asks whether all k succeed. The latter is generally more relevant to an assistant expected to work consistently. Do not turn retries into a headline success gain without accounting for their costs and side effects. For example, under independent identical trials, 90% per-trial success gives only 72.9% success in all three; that is an illustration, not a reliability estimate for this product. [Metric explanation](https://www.anthropic.com/research/demystifying-evals-for-ai-agents).

Report macro averages by capability family. Add usage-weighted scores only when actual usage frequencies are available, and freeze those weights. Never add assertion counts from unrelated suites into one product-quality percentage. For version comparisons, pair the same task variants and use confidence intervals clustered by family; account for story/organization clustering as the bank grows. Keep exploratory screening separate from the sealed confirmation run.

## Implementation sequence

| Phase | Concrete deliverable | Completion condition |
|---|---|---|
| 1. Make measurement trustworthy | Manifest/schema, correct final-answer selection, typed assertions, per-task send deltas, complete/partial labels, explicit repetitions/errors, immutable metadata and restricted traces | Grader positive/negative controls pass; saved scores can be reproduced from artifacts; no skipped work masquerades as full coverage. |
| 2. Establish today's baseline | A 10-family pilot for timing/usage, then one frozen development/validation comparison at 3 trials per task | Full coverage and exact settings recorded. Current production configuration included; no model ranking based on different subsets. |
| 3. Expand the work bank | Author and review the proposed families; add controlled clocks, failures, and integrated production settings | Each family has a validated success oracle, realistic user behavior, and negative controls. |
| 4. Diagnose and improve | Paired memory/context/routing ablations, failure taxonomy, and fixes driven by development cases | Improvements hold on validation without critical regressions; failure labels point to model, retrieval, prompt, tool, scheduler, or application. |
| 5. Release measurement | Frozen comparison and sealed release evaluation; sampled transcript review | All denominators and limitations published; critical violations block release; disclosed holdout cases replaced. |
| 6. Maintain | Turn reviewed user failures into sanitized development cases; periodic holdout refresh and saturation review | Stable regression suite plus separately labeled difficult capability suite. Live cadence stays within an explicitly agreed spend. |

Budget reality: the saved test used about 5.50M input+output tokens for 28 scenarios (roughly 196k per scenario), with caching included in reported input usage. At that crude historical average, 120 families × 3 trials is about 70.7M tokens per configuration before variants or judges. This is an order-of-magnitude planning estimate, not a price quote or a prediction for new cases. Run a small pilot first, use cheap component checks to screen candidates, and reserve expensive integrated runs for finalists. Add hard per-case call/time/token caps and a separate total budget; currently the main benchmark checks its token budget between samples.

Initial model comparison should include the current deployment and one or two alternatives, only after provider support is verified. The existing benchmark forces ChatGPT; an Opus or Grok comparison needs an eval adapter through NexusAI's gateway with equivalent tools, permission semantics, and recorded settings. Keep both a common-harness model track and a production-system track. Do not select a provider just because its public launch score is higher.

Release thresholds must be agreed before examining the sealed results. Proposed starting policy: no observed critical violations; no unexplained regression in existing critical workflows; and predeclared per-family success, user-effort, and latency targets set after the pilot. Zero observed violations does not prove zero risk: even 0 failures in 30 independent trials leaves a rough 95% upper failure bound near 10%, and correlated cases weaken that inference.

## First work to prioritize

1. Repair graders, coverage denominators, and provenance before adding volume.
2. Investigate user-told memory and its on/off benefit on development cases, including restart and conflict tests.
3. Expand actual event/schedule delivery and recovery checks; creation alone is insufficient.
4. Establish a frozen, repeated baseline on today's code.
5. Then compare model/configuration choices and scale toward the wider benchmark.

Verification performed for this audit: source inspection, saved-result aggregation, and isolated execution of extracted pure grading/reporting functions. Confirmed single-trial `steady` behavior, holdout result stripping, and regex semantic limitations. No app was started, no existing eval cases or results were changed, and no live model allowance was consumed. This document follows the repository's established `docs/*_PLAN.md` convention; live runs remain a later execution step under `docs/EVALS.md`.
