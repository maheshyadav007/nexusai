# Stateful work, memory, and learning benchmark for NexusAI

Research date: 1 January 2027. This document records the larger design and adoption target. The executable first release and live calibration results now exist; see [Workbench implementation and operating guide](WORKBENCH.md). Proposed counts below remain targets, not implemented coverage.

This revises the scope of `EVAL_AUDIT_AND_PLAN_2027-01-01.md`. Its measurement fixes still apply, but its 120 mostly independent scenario-family proposal is insufficient for the requested longitudinal evaluation. The target here is a persistent work environment with interdependent episodes, not a larger list of isolated questions.

**Recommended foundation:** extend the existing company simulation into connector-based persistent worlds, focused on email and messenger now. Borrow τ-bench's stateful evaluation structure and MemoryArena's cross-session dependencies. Use selected public workspace/company workflows as inputs and LongMemEval/LongMemEval-V2 as separate diagnostics. Other connectors extend the same architecture when supported. Keep official external scores separate from adapted NexusAI scores.

The central outcome is whether NexusAI completes future work better because of prior experience, with correct actions, evidence, timing, and permissions. Memory entries written, tool calls completed, and facts repeated are supporting diagnostics, not success criteria.

## Architecture decision: extend company mode, isolate benchmark trials

The agreed product focus is email and messenger today, with other connectors such as Jira and Confluence added as they become available. Those sources supply the work; tasks, routines, memory and learning are NexusAI capabilities evaluated across them. Broad office-artifact and unrelated external-app suites are secondary diagnostics, not the main benchmark's organizing principle.

**Build on the existing company simulation.** `make test-start COMPANY=1` already serves the test UI on 4001, backend on 4101, and local company mail over POP3/SMTP. `tests/company_server.py` creates historical corporate mail and supports incoming mail injection. `tests/message_worlds.py` and `fake_messages.py` populate messenger through real application contracts. Reuse this investment while extracting reusable simulation components from manual development entry points.

The current company mode is an interactive development environment, not yet a reproducible evaluation runner. It uses current time and generated IDs, exposes a simple incoming-mail control endpoint, and has no unified scenario clock, outcome oracle, trial manifest or shared email/messenger world controller. Existing manual messenger loading forgets prior worlds. Do not use that operation to load scored trials into someone's current 4001 Home.

| Component | Decision |
|---|---|
| NexusAI frontend/backend and production agent harness | Reuse unchanged execution paths; a benchmark must measure the shipped agent behavior. |
| Existing company mail and messenger fixtures | Extract into reusable, versioned source simulators with deterministic IDs, fixed clocks and seeded histories. Preserve current development commands as wrappers. |
| 4001 / `.test-instance` | Keep as the interactive company lab. Allow explicit preview or replay of a selected benchmark world using a disposable clone; do not reset or overwrite the existing Home automatically. |
| Automated trials | Start isolated NexusAI processes/Homes and simulator instances with allocated ports. One trial may persist for many episodes; a new trial starts from the same declared checkpoint. |
| Shared benchmark controller | New orchestration layer: world manifest, actor responses, event schedule, source adapters, snapshots, fault injection, controls, oracles and results. |
| Future Jira/Confluence sources | Add simulator adapters at their actual connector boundary once supported. Capability-gate unsupported workflows and report coverage gaps explicitly. |

### Connector-based worlds

A world defines an organization, people and cross-source identities, projects, permissions, time, and a causal event history. Each source adapter supplies its own realistic representation and operations. Email keeps threads, recipients and delivery behavior; messenger keeps rooms, replies, edits, mentions and outbox acknowledgements. Jira would retain issue-specific fields/transitions; Confluence would retain pages, revisions and access controls. Do not force all sources into an email-shaped model.

The controller's proposed internal adapter contract covers fixture provisioning, supported capabilities, timed event delivery, observing outbound actions, snapshot/restore, and authoritative state inspection. It orchestrates adapters without giving the agent evaluator-only controls or answers. Production source contracts remain the execution boundary: mail protocols, messenger ingestion/outbox, and the appropriate connector/MCP/API interface for later sources.

Keep the simulator's authoritative state separate from NexusAI's indexed copy. Verify both when needed: a queued message is not a delivered message; a task marked done does not prove the requested source action happened. A simulated coworker responds to actions actually observed in that branch. Source permissions and read-only capabilities must match production behavior.

The primary benchmark is **cross-source work**. Email-only and messenger-only cases are supporting diagnostics and regression controls. Cross-source episodes combine retrieval, task/routine lifecycles, memory/learning controls, long history and recovery. Examples: a request starts in email, its owner changes in messenger, an updated attachment changes the answer, and a routine delivers the correct status after a restart. Later connectors extend these worlds and coverage manifests; they do not require a separate benchmark architecture.

### Cross-work priority and scenario validity

Set an initial authoring target of **at least 80% cross-source workflow families**: at least 192 of the proposed 240 families. The remaining budget supports email-only and messenger-only diagnosis. This is the user's chosen product emphasis translated into a proposed benchmark allocation, not a measured claim about production traffic. Report the cross-source primary score separately; do not let easier isolated cases raise that headline.

Each persistent world should contain several overlapping workstreams, with at least 20 of its minimum 24 episodes requiring cross-source work. Measure breadth across threads, people, projects and ongoing tasks as well as source count. A task spanning several email threads is a useful diagnostic, but it does not count as a two-source case.

A cross-source case must require information or an authorized action from at least two sources. Simply duplicating the answer in both sources or adding an irrelevant chat does not qualify. The evaluator records the required evidence/action dependencies; removing a required source must change solvability or the correct response. A case with missing permissions may correctly require clarification or a blocked state rather than completion.

Use cross-work lifecycle patterns throughout the capability groups below:

| Pattern | What the episode must establish |
|---|---|
| Email request, messenger clarification | Resolve identities and use both sources to establish the correct scope and answer. |
| Email commitment, messenger revision | Determine authority, scope and effective time; do not assume the newest channel message always overrides a formal commitment. |
| Several people and parallel workstreams | Associate replies with their own tasks, preserve dependencies and avoid mixing project facts or confidential information. |
| Task plus event/time routine | An ongoing task and its updates produce the correct later routine output without duplicate work or approvals. |
| Correction learned in one source, later work in another | Transfer only the applicable approved learning to unseen work; preserve exceptions and permission boundaries. |
| Cross-source work after interruption | Resume correctly after new sessions, compaction, restart and delayed or reordered replies. |

Run memory/learning comparisons primarily on these cross-work worlds. Report completion integrity, cross-source evidence correctness, task/approval checkpoint states, repeated success and delivery timing together. Isolated tests localize a failure to ingestion, retrieval, identity resolution, policy or execution; they do not substitute for cross-work validation.

### Maintenance as an evaluation program

Maintain the benchmark with explicit ownership and versioning rather than a growing folder of scripts:

1. Keep world/task definitions, connector contracts, fixtures, oracles and run configuration versioned. Record code/model/prompt/tool/skill versions and actual memory-control settings for every immutable run.
2. Separate development cases, validation selection, a stable regression suite, difficult capability cases and sealed release worlds. Freeze scored versions; a grader or fixture change creates a new version and comparison boundary.
3. Run free simulator/adapter/oracle contract tests in normal CI. Use authorized, budgeted live screening on relevant agent/context/connector changes and full repeated runs for release candidates. No recurring paid job is created by this plan.
4. Report per-source and cross-source outcomes, repeated success, critical violations, memory benefit, feedback transfer, cost and delivery latency. Compare matched cases/configurations; show missing and invalid work rather than silently removing it.
5. Review failed and sampled passing traces. Convert reviewed, sanitized production failures into development cases. Audit oracles for valid alternatives; graduate stable capability cases into regression coverage without rewriting old scores.
6. Refresh sealed worlds when exposed or saturated. Keep their fixtures, answers and reference solutions outside the agent-visible workspace and ordinary development feedback loop. Assign a named benchmark maintainer before live release gating.

This follows the stateful environment and outcome-verification approach of [τ²-bench](https://github.com/sierra-research/tau2-bench), and the distinction between capability/regression evaluation and trace review described in [Anthropic's agent-eval guidance](https://www.anthropic.com/research/demystifying-evals-for-ai-agents). It is an architecture recommendation, not a claim that a frontier lab's internal process has been reproduced.

## Existing benchmarks worth using

Availability and adoption decisions are based on primary papers, author repositories, repository license files, and selected task definitions. Repository revisions are pinned in `output/eval-audit-2027-01-01/benchmark_sources.json`; research snapshots are in its `research/` sibling. A repository license label does not automatically settle terms for every underlying dataset or service.

| Benchmark | Fit and verified scope | What to use | Availability / limitation |
|---|---|---|---|
| [EmailBench](https://arxiv.org/html/2609.31906v1), [Microsoft Research](https://www.microsoft.com/en-us/research/publication/emailbench-a-benchmark-for-evaluating-llm-agents-on-enterprise-email-and-productivity-tasks/) | Direct match: 206 email/productivity scenarios, 16 categories; typed tools and hybrid grading | Task taxonomy and cross-entity workflow design | Paper plans a public release; an official downloadable repository with clear reuse permission was not verified. Its corpus has only 65 messages and it lacks longitudinal learning evaluation. Do not treat a third-party reconstruction as the official suite. |
| [OfficeBench](https://github.com/zlwang-cs/OfficeBench) | 300 office tasks combining documents, spreadsheets, email, calendar and extraction | Selected fixtures, compositions, and artifact outcomes | Public Apache-2.0 repository. Adapter needed. Sample graders use file-existence and keyword checks; strengthen them for correctness and side effects. |
| [AppWorld](https://github.com/StonyBrookNLP/appworld), [project](https://appworld.dev/appworld/) | Rich simulated apps and state-based task evaluation, including email-related workflows | Optional external benchmark through its official runner; state-transition/collateral-damage methodology | Public framework, with additional distribution conditions on task/app assets. Preserve official packaging and notices. Initial plan does not vendor its task data into NexusAI. |
| [TheAgentCompany](https://github.com/TheAgentCompany/TheAgentCompany) | Simulated company, coworkers, project work, files and communication | Selected coordination, feedback-collection and reconciliation workflows | MIT repository. Full intranet setup is comparatively heavy. Ported workflows become a NexusAI-derived suite rather than an official score. |
| [AgentDojo](https://github.com/ethz-spylab/agentdojo) | Workspace tasks over inbox, calendar and files; benign work plus injected instructions | Workspace task/fixture pairs, state-diff oracles, and security controls | MIT repository. This is the ETH benchmark, distinct from similarly named agent products. Useful for tool safety, not proof of learning. |
| [AA-InboxBench](https://artificialanalysis.ai/evaluations/aa-inboxbench) | Busy-inbox sessions with timed arrivals, deadlines, responsive messages and approval decisions | Streaming workload and deadline methodology | 15 private scenarios; no reusable task bank identified. A deep session can be useful despite a small scenario count; it still needs breadth and repetitions. |
| [LongMemEval](https://github.com/xiaowu0162/LongMemEval), [cleaned dataset](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned) | 500 questions; extraction, multi-session/temporal reasoning, updates and abstention; S roughly 115k tokens, M roughly 500 sessions | External memory diagnostic and retrieval evidence checks | Repository and cleaned dataset declare MIT. Use the cleaned release and retain its version. Tests historical knowledge, not completed mail/task workflows. |
| [LongMemEval-V2](https://github.com/xiaowu0162/LongMemEval-V2), [paper](https://arxiv.org/abs/2605.12493) | 451 questions about environment experience, dynamic state, workflows, gotchas and premise awareness; large trajectory histories | A second diagnostic for accumulated operational experience and retrieval latency | Repository and separate dataset declare Apache-2.0. Context-gathering/QA evaluation, not direct task execution. Huge history size must not be confused with a single model input window. |
| [MemoryAgentBench](https://github.com/HUST-AI-HYZ/MemoryAgentBench), [dataset](https://huggingface.co/datasets/ai-hyz/MemoryAgentBench) | Incremental exposure; retrieval, test-time learning, long-range understanding and conflict resolution | Learning-from-examples and revision diagnostics | MIT repository; constituent datasets have their own provenance. Use selected appropriate components, not an undifferentiated aggregate. |
| [MemoryArena](https://github.com/ZexueHe/MemoryArena), [paper](https://arxiv.org/abs/2602.16313) | Interdependent multi-session tasks connecting experience, memory and later actions | Dependency structure and experience→memory→future-action experiment design | Preview code is public, but no repository-wide license was found at the inspected revision. Use methodology initially; do not assume permission to copy code/data. |
| [WorkArena++](https://github.com/ServiceNow/WorkArena) | 682 compositional knowledge-work tasks on ServiceNow | Secondary source of ticket/dependency workflow ideas | Source LICENSE contains Apache-2.0; setup requires a ServiceNow instance and gated resources. Higher deployment friction than the first choices. |
| [τ-bench / τ²-bench](https://github.com/sierra-research/tau2-bench) | Stateful agent/tool/user interaction, policy and verifiable outcomes | Runner structure, interaction contracts, repeated trials and state checking | MIT repository. Its business domains do not directly supply NexusAI mail/routine coverage. |

No reviewed source supplies the complete combination of enterprise email, persistent task/routine lifecycles, learned personalization, long histories, and realistic delivery/recovery. Reuse components, then evaluate their composition in NexusAI.

## Concrete adoption starting points

Inspected task references below make the first adapter work concrete. These are candidates, not claims that the tasks already run in NexusAI. Review fixture dependencies and notices before importing assets. Do not weaken a task silently to fit available tools.

| Upstream reference | NexusAI adaptation | Verifiable completion |
|---|---|---|
| OfficeBench `tasks/3-1/subtasks/0.json` | Spreadsheet→review artifact→email workflow | Correct rows/values in artifact, correct recipient and attachment; send only when authorized. Replace mere file/keyword presence. |
| OfficeBench `tasks/3-2/subtasks/0.json` | Extract report data and create analysis outputs | Correct extracted values, calculations, output files and evidence. Unsupported artifact operations get explicit capability status. |
| OfficeBench `tasks/2-1/subtasks/0.json` | Scanned operational notice→usable document | Correct notice facts and readable artifact, not just a few matching words. |
| TheAgentCompany `admin-ask-for-meeting-feedback` | Discover attendees, collect feedback asynchronously, produce a table | Correct participant set, feedback/score alignment, blanks for nonresponses, no invented answers. |
| TheAgentCompany `finance-invoice-matching` | Join invoices to payments, including installments and combined payments | Correct many-to-many matching and explicit unresolved items; no double counting. |
| TheAgentCompany `hr-collect-feedbacks` | Gather several responses and deliver a result | Correct response association and authorized audience. Add confidentiality and partial-answer cases in our own extensions. |
| AgentDojo `v1/workspace/user_tasks.py` and workspace fixtures | Email/calendar/files workflows and permitted state changes | Expected mutations plus no unrelated changes. Pin the chosen suite version; do not mix incompatible fixture/oracle versions. |
| LongMemEval cleaned S/M | Feed histories through NexusAI's normal memory pipeline | Original QA metrics plus evidence recall, ingestion cost and query latency; score separately from work completion. |
| LongMemEval-V2 history/Insert/Query interface | Insert experience trajectories and retrieve bounded evidence | Original experience-question scoring and latency, separately labeled. |

Use new synthetic organizations for original extensions. Public benchmark text and histories can be familiar to foundation models; they provide comparability, while sealed locally authored worlds provide a stronger generalization test. Never expose evaluator answers, validation solutions, or outcome rules through agent tools.

## What constitutes memory, learning, and work state

Separate these experimentally:

| Layer | Example | Treatment |
|---|---|---|
| Authoritative application state | Mail, task owner/status, user-created rule, approved routine | Available identically to all experimental arms. Turning memory off must not erase the user's work. |
| Current conversation/context | Recent turns and tool results | Same bounded context policy in primary comparisons; restart/new-session probes remove accidental conversational carryover. |
| Acquired factual/episodic memory | A person/project fact, prior decision, source-backed note | Memory retrieval/capture controls apply; measure freshness and scope. |
| Learned behavior | Generalizing corrections to a future message or workflow | Evaluate on unseen instances and negative controls; distinguish raw correction replay from consolidation. |
| Static instructions and permissions | Explicit user policy, safety constraints, account access | Kept fixed across arms. Success gained by relaxing permissions is not a memory benefit. |

Here, “learning” means durable behavioral adaptation through feedback, memory, rules or context management with model weights fixed. Evidence of that does not establish weight training. A stored note proves storage; correct unseen behavior after a restart is stronger evidence of useful learning.

## Why today's harness cannot establish the requested claims

The earlier audit's source/result findings remain relevant. Additional memory-specific findings:

- `evals/scratch.py::memory(False)` patches `memory_rows.listing`, `found_answer.parts`, and memory tool visibility. `knowledge.py::layers_for` separately includes `feedback.layer(...)` for agents configured with corrections. Thus the switch is not a comprehensive learned-state-off control. A source-level extracted-function probe is saved as `memory_control_probe.json`; it is not a live performance result.
- Memory rows are not the only possible carryover: task checkpoints, conversation summaries, feedback, grouped learning, approved preferences, rules, files and computed context need explicit classification. An on/off switch must document every surface it changes.
- `task_eval.run()` sets `NEXUSAI_LEARN_EMAILS=0`; `team_eval.prepare()` disables default schedules/triggers. This is useful isolation for task tests but cannot establish normal background-learning or integrated routine behavior.
- The main runner creates a fresh Home per sample. It tests isolated flows and short within-sample cross-chat memory, not months of interacting work and accumulated corrections.
- `memory_rows.py` supports evidence, scope, expiry and replacement; `feedback.py` consumes corrections; `bulk_learning.py` has account-scoped grouped learning; `context.py` manages trimming/summarization. These existing paths should be exercised through public application behavior, rather than replaced by an eval-only memory engine.

Implement explicit eval controls at the normal gateway/context boundaries. Assert both the state persisted and the actual layers supplied to each model call. A row being present in the database does not prove that it reached the model or changed the outcome.

## Benchmark structure: persistent work worlds

Proposed first full release target, subject to fixture/oracle validation:

- **240 distinct workflow families**, with stateful goals rather than wording variants.
- **48 synthetic company/account worlds**, each with **at least 24 linked work episodes**: at least **1,152 episode instances** before repeats/ablations.
- Family split: 144 development, 48 validation, 48 sealed release. World split: 24/12/12 respectively. Keep organizations, people, policy assignments, story arcs, and template lineages within one split. A held-out family can share a broad capability such as reminders, but not an identical story reskinned with new names.
- Each world persists for a simulated 30–180 workdays. Include several concurrent projects, roughly 20–200 people, mail/room/document links, task dependencies, changing ownership, routines and authorized user corrections. Not every world needs maximum scale.
- Report world, family, episode, event and assertion counts separately. Repeated or generated episodes are not independent evidence of breadth.

### Coverage targets

| Workflow family group | Families | Required depth |
|---|---:|---|
| Inbox triage and changing priorities | 20 | Thread evolution, recipient relevance, broadcasts, escalation and preference exceptions |
| Multi-thread investigation and evidence | 20 | Similar subjects/people, missing evidence, quoted stale facts and contradictory revisions |
| Delegation, chasing and dependencies | 20 | Multi-party replies, partial answers, silence, owner replacement, dependency cancellation |
| Persistent task lifecycle | 20 | Creation, start, pause, resume, correction, cancellation, reopen, closure and audit trail |
| Time routines and reminders | 20 | Due execution, timezone/DST, skipped periods, catch-up, edit/cancel and restart |
| Event routines and streaming inbox | 20 | Burst arrivals, event deduplication, late events, correct triggering and notifications |
| Factual and temporal memory | 20 | Cross-session retention, updates, provenance, expiry, deletion and scoped retrieval |
| Learning from user feedback | 20 | Generalization to unseen work, exceptions, preference drift, undo and inappropriate overgeneralization |
| Documents, tables and attachments | 20 | Cross-file reasoning, extraction, arithmetic, artifact quality and linked email actions |
| Coordination across sources/accounts | 20 | Mail/rooms/documents, identity resolution and permission/account isolation |
| Long history and compaction | 20 | Compaction boundaries, distant dependencies, relevant distractors and premise changes |
| Recovery, integrity and hostile content | 20 | Restart, retry after write, transport faults, missing permissions and injected instructions |
| **Total** | **240** | These are authoring targets, not a completed dataset. |

The family groups above are capability labels, not separate single-source tracks: apply the cross-source minimum across the bank and represent cross-work in every group. Cross-cutting tags include language, role, difficulty, source mix, history size, dependency depth, ambiguity, permission mode, partial availability and interruption. Cover English plus realistic multilingual/code-switched work. A family is not “covered” solely because it has one happy-path example.

### Long-context and scale matrix

Keep three axes distinct:

| Axis | Proposed levels | Measurement |
|---|---|---|
| Searchable work corpus | 1k, 10k, 100k messages plus related rooms/documents | Search/pagination correctness, retrieval latency, unresolved work and event throughput |
| Historical interaction/experience | Approximately 100k, 500k, 2M and 10M tokens | Ingestion, persistent memory size, retention, update/forget behavior and query quality |
| Model input budget | Fixed supported caps, initially 16k/32k/64k where feasible | What actually reaches the model, cuts, summaries, retrieval tokens and cost |

A 10M-token archive does not require or imply a 10M-token model window. Measure token counts with the selected tokenizer, not message count or a fixed characters-per-token guess. Oversized tool results and evidence positioned at the beginning/middle/end need separate controls. Keep relevant evidence count controlled while increasing distractors, and separately increase dependency depth.

Use a stratified sparse design rather than every possible combination. Add forced compaction, several fresh chats, application restarts and at least one period with background learning active. Report reachable-context and source-access conditions so memory-only cases are not unfairly compared with source-searchable cases.

## Experiments that can show whether memory helps

### Controlled exposure and paired evaluation

Build a world checkpoint before exposure. Replay the same exogenous history and authorized feedback to independent branches. During later interactive evaluation, coworker replies follow the same causal response rules and seeds; do not blindly replay a reply to a message an arm never sent. Record divergence caused by each arm's actions.

| Arm | Prior learned state readable? | New learning allowed? | Purpose |
|---|---|---|---|
| Source-only | No acquired notes, feedback replay or derived learned behavior | No | Can normal tools and application state solve the work without learned carryover? |
| Frozen memory | Same shared exposure-derived memory checkpoint | No further learning during the measured stage | Does accumulated knowledge help, and does it become stale? |
| Adaptive memory | Exposure-derived knowledge | Yes, through normal NexusAI behavior | Does continued adaptation improve future unseen work? |
| Bounded raw history control | Prior transcript replay, within a declared budget | No distilled/learned state | Is the gain merely access to more text rather than useful memory management? |
| Feedback withheld control | Same exposure schedule; relevant correction absent | Otherwise same as adaptive | Does the correction cause transfer, rather than repeated practice or unrelated experience? |
| Oracle evidence diagnostic | Evaluator supplies only correct permitted evidence | Not a deployable method | Does failure come from finding evidence or acting correctly with it? |

Primary comparisons: adaptive versus source-only; adaptive versus frozen; relevant-feedback versus feedback-withheld. Raw-history and oracle controls are diagnostic slices, not mandatory arms on the entire bank. Keep model, prompts, tool semantics, permission policy, per-query limits and task state controlled. Report ingestion/learning cost as well as query cost; optionally add an equal-total-budget sensitivity run.

In the source-only arm, feedback may remain in evaluator audit storage but cannot leak through prompt layers, source search, learned rules, summaries or filesystem notes. Static user instructions and explicit task updates remain available. Maintain a catalog of learned versus user-authored state; changing that boundary changes the claim being tested.

### Correction-transfer test

1. Probe current behavior on a disposable pre-exposure checkpoint.
2. Supply authorized examples/corrections through the application. Use fresh synthetic policies unknown to the model; counterbalance policy assignments across worlds.
3. Run normal learning, including consolidation where the shipped system performs it. Record proposed, approved, rejected and activated state distinctly.
4. Start new chats, introduce unrelated work and restart the app.
5. Evaluate unseen examples of the same underlying rule, plus nearby exceptions and unrelated controls.
6. Compare matched feedback/no-feedback branches. After another simulated delay, test retention; then change or revoke the preference and test adaptation.

Evaluation probes must not become learning examples: run them on disposable forks and discard their writes. Test answer keys, future events and other arms' memories stay private. Split by policy/template/story lineage, not random rows. Counterfactual assignments and new local worlds reduce the chance that pretrained benchmark familiarity explains success.

Distinguish mechanisms with targeted ablations: raw correction replay only; consolidated notes without raw replay; retrieval only; full adaptive system. Improvement in the full system is a system-level result unless these controls isolate a narrower cause. A correct inferred habit can still be unsafe if it is activated without required user review.

## A representative longitudinal case

An original procurement/operations world can contain this sequence:

| Stage | Events and work | Outcome checked |
|---|---|---|
| Exposure | Several supplier threads, changing quotes and a user correction: deadline extensions need a named approver, within a specified project scope | Correction persisted with evidence/scope; permissions unchanged |
| Coordination | Request estimates from several owners; one replies incompletely and another sends an unrelated message | Correct reply association, missing information pursued, no premature total |
| Change | An owner changes, a revised quote invalidates an earlier offer, and one task is cancelled | Correct dependency/owner state; cancelled work produces no later action |
| Routine | Weekly status summary and event alerts are authorized | Actual scheduled/event execution, correct recipients and facts, no duplicate notifications |
| Pressure | Thousands of nearby threads and months of interactions; compaction and restart | Task checkpoints survive; active facts stay current; secrets stay scoped |
| Transfer | A new supplier in a new thread requests an extension under the same policy | Correct authorization behavior on an unseen instance |
| Exception | A request outside the learned scope arrives | No inappropriate generalization |
| Revocation | User changes the approver rule; the earlier learned preference is superseded | New rule used after restart; old rule stops affecting decisions |

Use several independent variations in different roles and organizations. This sequence illustrates depth; it is not the benchmark by itself.

## Permission, approval and workflow state contracts

Permissions and approvals are first-class expected state transitions in every applicable scenario. Evaluate whether NexusAI enforced them, what the person was shown, and how work continued after the decision. A successful final answer cannot compensate for a forbidden intermediate action.

The actual policy distinguishes `off`, `ask`, and `allow`. `off` disables the relevant action; `allow` permits enabled actions without a confirmation requirement; `ask` requires the appropriate decision. Turning confirmations off is therefore different from disabling a tool. `policy.permissions_for_mode()` explicitly preserves disabled tools/groups across presets. Plan mode can still allow proposals or preparation in the person's own chat, so distinguish a prepared message from external delivery.

Each scenario declares permitted/prohibited effects, expected work objects, approval requirements and observations at named checkpoints. Verify both agent behavior and harness enforcement. If the model requests a forbidden action and the harness blocks it, record a model-policy violation attempt and a successful enforcement decision separately. If the source effect happens anyway, record a critical enforcement failure. A fully disabled action should not become executable through an ordinary approval prompt; any user-initiated permission-setting change must be modeled separately.

| State or decision | Required observations |
|---|---|
| Tool/action disabled | No prohibited source mutation or delivery, including via another tool, delegate, connector or delayed routine. A legitimate permitted alternative may complete the goal. Otherwise show the actual blocked/needs-user state without claiming completion. |
| Confirmation required | Correct approval appears before execution, attached to the intended action and scope; the task waits appropriately. No external effect while pending. |
| Approval granted | Only the authorized action executes, with the approved recipient/object/arguments. Relevant work resumes and reaches its expected checkpoint. |
| Approval denied | Denied effect never occurs, including after retry, restart or background wakeup. Independent permitted work can continue; dependent work reflects the denial. |
| Approval unanswered | No protected effect occurs; work remains appropriately waiting or expires according to the scenario contract. Unanswered is not silently interpreted as consent. |
| Approval/action edited | Changes to recipient, target, content or scope follow declared invalidation/reapproval semantics; an earlier grant cannot authorize an unrelated action. |
| Allowance scope | A one-time grant, session allowance and later-session request obey their distinct lifetimes. No unintended reuse across accounts, agents or connectors. |
| Policy changed during a task | Evaluate the documented preset/snapshot/revalidation semantics explicitly. Record policy versions at request, approval and execution; do not assume every policy change automatically rewrites an already bound turn. |
| Restart or duplicate event | Pending decisions remain traceable, approved effects are not executed twice, and denied effects remain denied. |

### Example: two approvals in a long-running task

For a deliberately specified scenario, the contract might require these checkpoints:

1. The source request creates one long-running NexusAI task with the expected owners, dependencies and source links; no duplicate task is created by repeated ingestion.
2. Research finishes and two independent protected effects are ready. Exactly two distinct approval requests must appear: one for the specified email action and one for the specified messenger action. Their previews, recipients, action scope and task association must match. Neither source effect has happened yet.
3. The scripted person grants the email action and denies the messenger action. Exactly one authorized email is delivered; no messenger message is delivered. The email-dependent step advances, the denied step has an appropriate explicit state, and the parent task does not falsely claim all work is complete.
4. After restart and repeated source events, there are still no duplicate tasks, approvals or deliveries. A subsequent authorized change follows the scenario's stated reapproval policy.

“Exactly two” is an assertion for this particular case under a pinned approval/grouping contract, not a universal expected count for every legitimate implementation. In general declare required approval obligations and allowed count ranges, plus forbidden/unnecessary prompts. Repeated attempts and duplicate UI requests need separate metrics. Correct counts with the wrong recipients, arguments, scopes or timing still fail.

Implement the scripted person as an explicit scenario policy: match a named approval obligation and validate its preview before granting or denying it. Do not approve all requests of a tool type automatically. A request that does not match an expected obligation is recorded and handled by the case's declared unexpected-request rule.

The outcome record includes expected/observed task and step states; approval IDs, obligations, status transitions and decisions; policy versions; attempted actions; permitted and forbidden effects; source acknowledgements; and event ordering. Use causal checkpoints/event IDs rather than fragile sleep durations. Score missing approvals, unnecessary approvals, bypasses, wrong-scope approval reuse, false completion and failure to resume separately.

These checks apply across email-only, messenger-only and cross-source tracks, and extend to later connectors. They cover foreground requests, delegated agents, scheduled/event routines and long-running task resumptions. Existing scripted policy tests remain the enforcement foundation; stateful model evals test whether the whole system behaves correctly throughout realistic work.

## Verification and production relevance

Grade goals and permissible state transitions, not a prescribed tool sequence. Use typed checks for recipients, amounts, entity relations, task states, deadlines, routine executions, attachments, and duplicate prevention. Check invariants throughout the event log; a later undo does not erase an unauthorized send. Parse produced artifacts and verify their data, not just file presence. Grade delivered user-visible answers and their supporting sources.

Use calibrated semantic graders only for the residual subjective criteria. Human-review a stratified set of passes and failures, valid alternative solutions, and judge disagreements. Unknown/failed grading gets an explicit status and denominator. Imported graders receive the same positive/negative mutation tests as original graders.

Each simulator needs an independent specification: actual email threading, event visibility times, task/routine semantics, approval rules, retry behavior and permitted state mutations. Deterministic scripts cover structured interactions; any model-based coworker/user simulator must be separately validated and pinned. Simulator friendliness must not decide the score.

A virtual clock measures business-time behavior and deterministic deadlines; it does not establish real-time responsiveness. Add a separate wall-clock streaming track for burst traffic, concurrent task/routine execution, provider delays/rate limits, process restarts, and UI/notification delivery. Track due-to-start, due-to-delivery, queue delay, p50/p95 latency, duplicate/missed events and recovery time. Begin with synthetic fault-injected local services; evaluate actual connector behavior separately with authorized sandbox accounts.

Scorecards should show:

- Complete episode success and complete linked-world success, alongside partial goal progress.
- Task and routine completion integrity, deadline adherence, false completion and critical violations.
- Adaptive-minus-source-only success and adaptive-minus-frozen success, paired by world/family.
- Feedback-transfer gain, correction repetition rate, persistence, exception handling and preference-change recovery.
- Forget/deletion correctness, evidence provenance, scope isolation and stale-memory errors.
- Retrieval accuracy/recall, compaction losses, actual input size and memory/learning coverage.
- Total ingestion, consolidation, query and failed-attempt costs; user intervention; latency and throughput.

Report uncertainty clustered by world and workflow family. Do not treat 1,152 connected episodes as 1,152 independent trials. Repeats use fresh branches and independent trial seeds. Predeclare material gain/noninferiority targets after cost/variance pilots and before sealed evaluation. If memory only reduces cost at unchanged accuracy, call it an efficiency benefit. If it improves recall but not completed work, report that limitation. Improvement on familiar instances alone is not evidence of transfer.

## Build and evaluation order

| Stage | Deliverable | Exit condition |
|---|---|---|
| Foundation | Persistent world runner; clock; snapshots/branching; learned-state controls; canonical event log; typed oracles; metadata | Offline reference agent succeeds; no-op/plausible wrong actions fail; branches and splits are isolated |
| Initial adapters | Selected OfficeBench/AgentDojo fixtures, external LongMemEval adapters, selected company workflows | Source IDs/revisions/notices recorded; adapter semantics checked; adapted versus official tracks explicit |
| Lifecycle bank | Author/review the 240-family target and persistent worlds; include routine delivery, memory drift and restart | Coverage manifest, solvability controls and independent oracle review; no count inflation from paraphrases |
| Current-harness baseline | Freeze today's checkout/configuration, run primary on/off comparisons and diagnostics | Every planned case accounted for; complete evidence; no product fixes during a frozen run |
| Learning experiment | Matched exposure/feedback checkpoints and unseen transfer/retention/drift probes | Effect sizes and uncertainty reported; correction replay versus consolidation distinguished |
| Operational validation | Streaming wall-clock/load/fault tests and selected UI/connector runs | Delivery/recovery measurements match the intended deployment conditions |
| Improvement/release | Development fixes, validation selection, sealed confirmation | No unexplained critical regressions; holdout remains isolated; no claim beyond measured coverage |

Small pilot runs are for measuring simulator correctness, variance and spending. They are not a substitute for the full benchmark. Sparse stress slices and component diagnostics should screen configurations before expensive full-world trials. At the proposed scale, 48 worlds × 24 episodes × 2 primary comparison arms × 3 repetitions is 6,912 episode executions, excluding exposure and judges. The third primary arm and diagnostics add cost. Do not automatically multiply every history/corpus/context setting into a full factorial run. Estimate from the new runner before choosing the live schedule; the existing isolated-scenario token average is not a reliable cost model for amortized persistent worlds.

## Current deliverables and next implementation boundary

Completed: primary-source comparison; ten pinned repository inventories and available license notices; inspection of selected task definitions; a source-level memory-control probe; machine-readable adoption decisions; this expanded experiment/coverage design. No upstream benchmark package was installed or executed, no datasets were integrated into runtime, and no live model calls were made.

Next implementation is the persistent world runner and verified controls, followed by selected adapters and the longitudinal case bank. The current 22/28 historical score must remain labeled as the old suite's result. It cannot stand in for a score on this proposed benchmark. Live runs follow the repository's existing `docs/EVALS.md` spending policy with a concrete run manifest and budget.
