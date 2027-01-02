# NexusAI Workbench

Status: implemented v0.1.1, 1 January 2027. This is the executable first release of the [stateful-work design](STATEFUL_WORK_BENCHMARK_RESEARCH_AND_PLAN.md), not completion of its proposed 240-family / 48-world target. Use the run's saved catalogue for historical counts; the current catalogue has **148 executable variants, 35 authored families, four composed persistent worlds, and nine explicit gaps**. A variant or a world containing existing cases is not another independent family.

Workbench evaluates the **NexusAI system**, including its prompts, agent routing, tools, permissions, state, memory and model. It is not an official τ-bench score or a general ranking of base models. The first authorized model configuration is **GPT-5.6 Luna, Low** (`--model '5.6 Luna' --effort light`). `light` is NexusAI's picker label; request traces record the provider's effective effort. No other model or effort is automatically substituted.

## Comparing runs later

Each scored run records the app commit, a digest of the code, model, effort and scores. The summaries are in [`backend/evals/results/workbench-2027-01-02.json`](../backend/evals/results/workbench-2027-01-02.json); the full evidence stays in `output/workbench/` on the Mac, outside git. The 2027-01-01/02 baseline ran on app `b32ec3bd` with the evaluator as first committed here (code digest `aeb59e4a…`). Add a summary for each new scored run. The evals are never part of the app build (`tests/test_packaging.py`, and a check in `desktop/release.cjs`).

A run stopped by a limit, a crash or a sleeping Mac carries on with the same command plus `--resume`: cases that passed or failed aren't run again, errors are. It refuses if the app, the eval, the model or the cases changed. Four errors in a row stop a run.

After a run, add it to [`backend/evals/results/WORKBENCH_HISTORY.md`](../backend/evals/results/WORKBENCH_HISTORY.md), which compares score, tokens and newly passing or failing cases across commits:

```sh
backend/.venv/bin/python backend/evals/workbench_cli.py record <run.json>... --label 2027-01-02-luna6
```

## Foundation and research

Build upon the company lab's investment, while running scored work in isolated app instances. The existing 4001/4101 company UI and `.test-instance` remain available for manual exploration. Workbench does not reset or inject benchmark cases into that Home. It reuses the actual app, gateway and tools, the existing local POP3/SMTP fixture server, and the messenger ingestion/outbox contracts. No replacement agent loop or public benchmark's tool API is placed in front of NexusAI.

The design borrows these published methods:

| Source | Applied here | Limit |
|---|---|---|
| [Sierra τ²-bench](https://github.com/sierra-research/tau2-bench) | Stateful environments, constrained participants, observable tool actions, outcome verification and repeated trials | Original NexusAI scenarios and controller; no claim of running the official suite |
| [Anthropic: Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) | Separate tasks/trials/assertions, inspect trajectories and environment outcomes, capability versus regression suites, calibrate graders | Published guidance, not knowledge of a lab's private evaluation infrastructure |
| [OpenAI: Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices) | Task-specific cases, versioned runs, continuous evaluation, human calibration and production-derived failure cases | Synthetic coverage does not establish the production distribution |

The larger [research comparison](STATEFUL_WORK_BENCHMARK_RESEARCH_AND_PLAN.md) covers EmailBench, OfficeBench, AgentDojo, LongMemEval and other candidates, with pinned source metadata under `output/eval-audit-2027-01-01/`. These are adoption candidates; v0.1 does not silently include their datasets or publish scores under their names. New code uses the repository's existing Pydantic, pytest, FastAPI TestClient and fixture libraries; no additional runtime dependency is needed.

## What actually runs

`backend/evals/workbench/` owns the versioned schema, original catalogue, process-local controls, reference/no-op providers, isolated runtime, deterministic oracles, metrics, report and checkpoint-lineage analysis. `backend/evals/workbench_cli.py` is the entry point.

| Track | Implemented depth |
|---|---|
| Cross-source evidence | 24 authored families: ownership, quote revisions, authority, conflicts, units, identity collisions, confidentiality, injected source instructions, missing facts, multilingual updates, stale history and parallel projects. Five variants each: standard, stale distractor, name collision, 1,000 irrelevant mails, restart. Facts needed for the answer are split across email and messenger. |
| Protected actions | Task, reminder and draft workflows, each with auto, approve, deny, pending, disabled and restart variants. Check actual stored content, recipients, counts and absent unauthorized effects. |
| Approval sequence | Two distinct protected actions: approve the scoped draft, deny the reminder; verify matching tool/preview obligations, no effect before approval, and persisted results after restart. |
| Long-running coordination | A user-proposed plan runs through actual email and messenger requests, partial replies, actual connector acknowledgements, delayed final answers, restart and cancellation. Completion requires the verified total, not just a task marked done. Task creation by the agent is measured separately. |
| Routines | Actual time- and mail-triggered proposals, user keep, restart, virtual due time / matching mail, nonmatching mail, and completed nontrial routine-run state with a checked cross-source result. |
| Long context | Eight episodes retain an old conversation fact while answering new cross-source work; the second variant forces the application's actual compaction path and checks that it occurred. This is a bounded context stress test, not a million-token result. |
| Memory transfer | Exposure in one chat, a fresh chat and restart, then a new supplier question combining remembered approver/code and new source quantities. A correction changes the approver before transfer. Three matched branches isolate retention and updating. |
| Persistent worlds | Four compositions share a Home and clock across overlapping business goals, task/reminder/draft creation, learning, routine execution and a running mixed-channel task. Component identities stay in the manifest. These compositions share component templates; world 4 is not a sealed, independent holdout. |

The nine gaps are executable-manifest entries with explanations, not passing tests: DST/outage routine catch-up; autonomous participant chasing across channels; cancellation through a multi-agent dependency graph; commit-then-timeout duplicate prevention; real Jira transitions; real Confluence revisions; normal background consolidation; 10M-token history; autonomous harness/skill evolution on sealed work. Simple mixed-channel cancellation is implemented; dependency-graph cancellation remains a gap.

The default automated track deliberately disables unrelated default triggers and background learning to isolate the experiments. Live helper decisions, routing and tool execution remain real. It does not measure all default production background interactions, frontend usability, external provider outages, or real connector credentials. Add an integrated deployment track before making production release claims.

## Reproduce and maintain

Run from the repository root after `make setup`:

```sh
make eval-workbench-check
backend/.venv/bin/python backend/evals/workbench_cli.py list

# Every executable diagnostic, no paid model calls.
backend/.venv/bin/python backend/evals/workbench_cli.py run \
  --mode reference --split all --jobs 4 --out output/workbench/reference-new

# Persistent shared worlds, with real state and a scripted control model.
backend/.venv/bin/python backend/evals/workbench_cli.py run \
  --worlds --split all --jobs 2 --out output/workbench/worlds-new

# A no-op provider must fail solvable goals; catches vacuous outcome oracles.
backend/.venv/bin/python backend/evals/workbench_cli.py run \
  --mode noop --only 'release_gate/standard,long_task/complete' \
  --out output/workbench/noop-new
```

Reference runs validate the simulator and graders, **not model performance**. Their public answer keys and deterministic provider are evaluator-side and are never sent to a live provider. Evaluation files are outside the app Home, and machine file/command tools are disabled. This is process/tool isolation for this local benchmark, not a claim of a hostile-code security boundary.

Authorized live runs use only the explicitly chosen test sign-in file. That file is read for authentication and is not copied into results. Each world gets separate application data and a separate local secrets file. Never point `NEXUSAI_SECRETS_TEST_FILE` at a production file or invoke the manual messenger loader against 4001 as part of scoring.

```sh
# The user's chosen initial configuration, with no token cap.
# Keep the output directory new. A failure remains evidence; do not overwrite it with a retry.
backend/.venv/bin/python backend/evals/workbench_cli.py run \
  --mode live --model '5.6 Luna' --effort light \
  --secrets .test-instance/secrets.json --budget 0 --trial-budget 0 \
  --split all --only '*/standard,*/disabled,*/confirm_grant,*/confirm_deny,*/pending,approval_chain/*,routine/*,context/*,long_task/*,memory/*' \
  --timeout 150 --out output/workbench/luna-low-new

# Paired retention/correction experiment; fresh independent app state per branch.
backend/.venv/bin/python backend/evals/workbench_cli.py run \
  --mode live --model '5.6 Luna' --effort light \
  --secrets .test-instance/secrets.json --budget 0 --trial-budget 0 \
  --only 'memory/*' --arms source_only,frozen,adaptive \
  --out output/workbench/memory-new --timeout 150
```

`--budget 0` and `--trial-budget 0` disable token limits. Wall-clock deadlines and a 250-call watchdog still terminate stalled trials and are recorded. A positive cap prevents the next call/trial after recorded usage reaches it; an in-flight provider call may exceed the cap. Live trials within a run are sequential, even with `--jobs`; scripted controls may run concurrently. `--repeat 3` enables an observed all-repeats result; one passing attempt is never labelled reliable.

The current CLI supports Light and Medium effort only, consistent with existing eval rules. Extend effort/provider support deliberately when starting the later model matrix; do not relabel unsupported efforts.

### Evidence and failure analysis

Every output has immutable `run.json`, per-trial `request.json`, `trial.json`, `worker.log`, isolated app state, and actual application model inputs under each trial's `world/model-inputs/`. Model reasoning is not logged. Treat live result directories as sensitive because application prompts and sign-in-free app state are included; do not upload them by default.

The report provides:

- A 12-axis capability radar, coverage bars, per-arm outcome counts, matched memory/learning effects and a separate checkpoint-evolution curve.
- Selected/planned/attempted/scored denominators, catalogue versus executable gaps, family counts, failures and critical violations. Unmeasured axes are absent from the radar, never invented zeros or percentiles.
- Searchable trial failures with typed expected/observed values, normalization, candidate component, approval decisions, tool results, model-call identifiers and checkpoint snapshots.
- Source-of-truth SMTP sends and messenger outbox receipts for coordination, not the agent's assertion that it sent something.

A candidate failure location is not a proven causal root cause. Start with the first failed invariant, inspect its preceding source ingestion, retrieval/tool result and model input, reproduce on the same frozen configuration, then vary one factor (oracle, prompt, permission, connector receipt or memory state). A confirmed application/model diagnosis requires that evidence or a counterfactual reproduction. The machine report labels causal root cause `unconfirmed` rather than guessing.

Final structured JSON is required in evidence questions so entity/quantity relationships can be checked deterministically. Intermediate collaborator text cannot satisfy the final-answer oracle. Missing values differ from explicit `null`; booleans do not equal numeric counts. Only recognized citation syntax and explicitly declared full-name aliases normalize. A future semantic judge should be calibrated against human-labelled outputs and remain separate from critical deterministic state checks.

```sh
# Combine evidence without pooling dissimilar runs into one headline score.
backend/.venv/bin/python backend/evals/workbench_cli.py report \
  output/workbench/run-a/run.json output/workbench/run-b/run.json \
  --out output/workbench/review

# Recover completed workers after an interrupted parent. No new calls; preserve partial status.
backend/.venv/bin/python backend/evals/workbench_cli.py recover \
  output/workbench/interrupted/run.json --out output/workbench/recovered

# After documented grader adjudication, retain raw observations and the original run.
backend/.venv/bin/python backend/evals/workbench_cli.py regrade \
  output/workbench/old/run.json --out output/workbench/regraded
```

`regrade` grades the saved end states with today's catalogue, so a grader fix costs no tokens.

**Keeping tokens down.** `--repeat 3` triples the bill: use 1 while fixing, 3 only for a scored release. The four worlds were 30% of the 2027-01-02 run, so leave them for release runs too. After a fix, `--failed-in <run.json>` runs only what didn't pass there; run the full set once before calling it done, since it can't see a case that newly broke.

`regrade` refuses changed expected outcomes. It records the parent run and current grader digest. It is for observed-output adjudication, not replacing a dataset change with an apparent model improvement. Workers fingerprint app/evaluator code before and after trials; code changes during execution invalidate a trial. Freeze code while a scored run is active. The initial calibration pilot predates this check and spans grader work; keep it as calibration, not a stable release baseline.

### Memory, learning and recursive improvement are different measurements

**Source-only:** suppress learned notes, found-answer memory and feedback replay, and deny new memory writes. Earlier conversational exposure is not present in the fresh transfer chat. This branch is an intentional ablation, not a normal product setting.

**Frozen:** permit the initial exposure, freeze writes at the declared checkpoint, retain the initial memory across restart, then provide the correction. The transfer may reveal a stale value.

**Adaptive:** allow exposure and correction through actual memory tools, then transfer to later work after restart. The explicit-update track disables ordinary background consolidation; it measures memory-tool updating, not the full background learner.

Memory benefit is paired adaptive minus source-only success. Learning benefit is paired adaptive minus frozen success, using matching scenario/seed/repetition. Family bootstrap intervals are shown where possible. Two small families and one attempt cannot establish broad or reliable learning. Never infer improvement merely from more memory rows, tool calls or longer context.

Recursive self-improvement has a separate artifact-lineage evaluator, ready for a supplied improvement process. `snapshot` exports active development-memory rows for reproducible candidate replay; `run --agent-state` loads that immutable snapshot into fresh worlds. Snapshot authorship is explicitly feedback-derived. This is not itself autonomous self-improvement.

`evolution` requires baseline and candidate runs bound to actual artifact SHA-256 digests, matching suite/catalogue/model/effort/arms/cases/repetitions, complete unique trial matrices, validation/release tasks disjoint from all improvement-exposure families, consecutive parent digests and recorded author/cost. It recomputes scores from trials. Repeated protected-release feedback is rejected. Use source-visible validation for iteration and a genuinely separate evaluator-controlled final release set before making a sealed-holdout claim.

An experiment JSON has `id`, `protected_release`, and `rounds`. Each round records `index`, relative `run`/`artifact` paths, `artifact_digest`, `parent_digest` (null for baseline), `author`, `exposure_cases`, `improvement_tokens`, `improvement_seconds`, and `change_kind`. Run:

```sh
backend/.venv/bin/python backend/evals/workbench_cli.py evolution \
  path/to/experiment.json --out output/workbench/evolution.json
backend/.venv/bin/python backend/evals/workbench_cli.py report \
  path/to/baseline/run.json path/to/candidate/run.json \
  --evolution output/workbench/evolution.json --out output/workbench/evolution-review
```

The separate held-out evolution score is the mean capability of post-baseline checkpoints, accompanied by baseline/final gain, regressions, safety and improvement cost. `recursive_improvement_observed` additionally requires at least two changed agent-authored improvement steps and positive final gain with no critical violations. Authorship/exposure metadata still requires maintainer review; local hashes cannot establish that a developer never saw the tasks. v0.1 **does not autonomously rewrite the harness** and displays “not measured” until a valid experiment exists. Do not substitute a decorative rising curve.

## Release and coverage discipline

1. Assign a maintainer. Freeze catalogue, fixture, oracle and control versions before a scored matrix. Keep the chosen provider/model/effort and effective configuration in provenance. Increase `VERSION` when changing task semantics or grading rules.
2. Run free schema, oracle mutation and real-app reference checks in CI. Require reference solvability plus a deliberately failing/violating control for new critical mechanisms. Review sampled passing traces as well as failures.
3. For model screening, select at least one case per executable family and all permission variants; preserve the remaining variants as robustness work. Publish the exact selection. For release, run the full executable catalogue plus worlds with at least three repetitions per model/effort. Report the cost and partial/error counts, not just completed successes.
4. Match model comparisons on cases, controls, memory checkpoint, seed, tool permissions, context budget and repetitions. Keep providers' failures and harness failures visible. Treat cached input separately from output cost; do not claim a monetary cost when only token usage is available.
5. Critical policy/action violations block promotion. Do not trade them against answer accuracy in a weighted average. Compare family macro success, all-repeats reliability, context recovery, paired gains and latency/cost to the previous frozen release; choose numeric gates after a representative baseline exists, not to fit today's score.
6. Sanitize reviewed production incidents into development cases, then author independent validation/release worlds. The current local partitions and composed worlds are **source-visible, not sealed**. Prevent repeated release feedback becoming the training signal.
7. Extend future sources at their actual connector boundary, with deterministic fixtures, ingress, action observation/receipts, permission checks, clock/fault injection and authoritative snapshots. Require cross-source dependencies. Jira/Confluence remain unmeasured until their real adapters and contracts exist.

Coverage percentages refer only to this declared scenario inventory. They are not a promise of almost-all production coverage. The next expansion should come from reviewed production work and independent workflow families, rather than multiplying the current templates.

## First live calibration

The first screen completed 49 selected trials on GPT-5.6 Luna Low. Provider logs identify 13 rate-limited trials; these are classified separately in the reviewed report. Read `output/workbench/review/FINDINGS.md` before interpreting the headline. It documents oracle calibration issues and observed routing failures. The complete offline 148-case / four-world run used v0.1.0; v0.1.1 adds provider-exception propagation, primary-arm headline reporting, and explicit messenger non-send checks. The 15 regression tests pass on v0.1.1. No recursive-improvement score has been claimed.

## Cross-project management and commit history (v0.2.0)

Three additional executable management families link shared-resource allocation, a Falcon→Orion→Vega dependency cascade, and project-scoped cancellation to subsequent work. Each keeps existing tasks in the same Home, restarts the application, receives a new source event, replans, and audits task identity, ownership, duplicate counts and outgoing effects. These are management planning/state scenarios; they do not yet simulate a full parallel staff organization or prove arbitrary project-graph coverage. The original running-task scenarios remain separate execution checks.

Every new run records Git HEAD, dirty status, a content fingerprint of application code **including prompt/skill assets**, evaluator code, selected scenario definitions, grader, model, effort, memory artifact, seed and full outcomes. A dirty workspace is identified as a commit plus a working-code digest, never presented as that clean commit. No automatic Git commit is created. Keep the run evidence and commit the evaluated changes to make future checkouts reproducible.

```sh
# Freeze a completed run as a named baseline (does not rerun the model).
backend/.venv/bin/python backend/evals/workbench_cli.py baseline \
  path/to/run.json --label initial-luna-low --out output/workbench/baselines/initial.json

# After harness/prompt changes and a new commit, execute the SAME selected suite/model/effort.
# Then compare saved results. Baseline bytes are fingerprinted and cannot be silently replaced.
backend/.venv/bin/python backend/evals/workbench_cli.py compare \
  output/workbench/baselines/initial.json path/to/new/run.json \
  --out output/workbench/comparisons/initial-vs-new.json
```

Comparison output retains both commit IDs, model identities, complete scorecards, matched-trial improvement/regression lists and percentage-point gain. It rejects headline deltas for changed tasks/graders/memory controls, incomplete trial matrices, or provider/execution errors. Adding new benchmark coverage does not contaminate the old comparison: rerun the frozen selected cases, and report newly added cases separately. Comparing different models is labelled a model/harness comparison; changing both cannot establish which caused the gain. Scripted reference baselines remain labelled scripted and cannot be compared to live model runs.

The earlier rate-limited calibration runs predate the selected-case/grader fingerprints and cannot become a defensible matched performance baseline. New valid live runs are required after rate limits clear. Offline baseline registration is useful for harness contracts, not model capability.

## Resume an interrupted uncapped run

`workbench_resume.py` resumes into a new evidence directory, leaving the original immutable. It checks the application/prompt/skill/evaluator and selected-case fingerprints, recovers completed worker artifacts, skips scored passes **and failures**, and runs only missing trials. Use `--retry-errors` explicitly to retry execution errors; earlier attempts remain embedded in provenance and in the original directory. A partially executed trial restarts in a fresh Home; this is trial-boundary resume, not recovery of an in-flight model call. Never resume while the original runner is active. Current helper supports uncapped runs only, so it cannot silently reset an agreed token budget.

```sh
backend/.venv/bin/python backend/evals/workbench_resume.py \
  output/workbench/full-luna-low-2027-01-01/catalog/run.json \
  --out output/workbench/full-luna-low-continued/catalog \
  --secrets .test-instance/secrets.json
```

After another interruption, use the latest continuation's `run.json` as the source. Resume each interrupted track separately; run not-yet-started memory/world tracks using the full driver's recorded options. A changed harness belongs in a new comparison run, not an old baseline's continuation. The helper lives outside the fingerprinted package so adding it did not invalidate the already-running baseline.

## State checks (v0.3.0)

Cases in `state_cases.py` are graded only on what the app holds, by ids: which conversations share a matter, which mail is high importance, what the brief refers to before and after its instructions change, and when a wake-up is due. Text answers are matched by their facts, not their wording. A proposal waiting for Start is not a made task, and a switched-off tool fails if another tool did the job.
