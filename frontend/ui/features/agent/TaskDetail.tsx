"use client";

import { useState } from "react";
import type { TeamTask } from "@/ui/client/contracts.generated";
import { useRelativeTime } from "@/ui/client/format";
import { plainText } from "@/ui/client/plainText";
import { useAgentName, useCancelTask, useContinueTask, useNoteOnTask, usePauseTask, useResumeTask, useRetryTask, useTeamTask } from "@/ui/client/work";
import { Icon } from "@/ui/icons";
import { Badge } from "@/ui/primitives/Badge";
import { Button } from "@/ui/primitives/Button";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { t, type StringKey } from "@/ui/strings";

const TASK_TONE: Readonly<Record<string, "neutral" | "accent" | "success" | "warning" | "danger">> = {
  queued: "neutral",
  working: "accent",
  input_required: "warning",
  blocked: "danger",
  reported: "warning",
  verified: "success",
  rejected: "danger",
  failed: "danger",
  canceled: "neutral",
  paused: "neutral",
  waiting_budget: "warning",
  waiting_event: "accent",
};
const OPEN = new Set(["queued", "working", "input_required", "blocked", "reported", "paused", "waiting_budget", "waiting_event"]);
// A long task's controls (SUBAGENTS_RESEARCH_MESSAGES_PLAN A2): what each state allows.
const PAUSABLE = new Set(["queued", "working", "input_required", "blocked", "waiting_event"]);
const HELD = new Set(["paused", "waiting_budget", "waiting_event"]);
const CONTINUABLE = new Set(["working", "blocked", "paused", "waiting_event", "input_required"]);
const STEP_MARK = { pending: "time", in_progress: "activity", done: "check" } as const;

/** A long task's plan and where it stands: what its next run starts from. */
function PlanAndCheckpoint({ task }: { task: TeamTask }) {
  const relative = useRelativeTime();
  const plan = task.plan ?? [];
  const point = task.checkpoint;
  if (!plan.length && !point) return null;
  const done = plan.filter((step) => step.state === "done").length;
  return (
    <div className="flex flex-col gap-3">
      {plan.length ? (
        <section aria-label={t("team.task.plan")} className="flex flex-col gap-1">
          <h4 className="flex items-center gap-2 text-ink-muted">{t("team.task.plan")}<span className="tabular-nums">{t("team.task.planProgress", { done, total: plan.length })}</span></h4>
          <ol className="flex flex-col gap-1">
            {plan.map((step, index) => (
              <li key={index} data-testid="plan-step" data-state={step.state} className="flex items-start gap-2">
                <Icon name={STEP_MARK[step.state ?? "pending"]} className="mt-1 h-3 w-3 shrink-0 text-ink-muted" />
                <span className={step.state === "done" ? "text-ink-secondary" : "text-ink-primary"}>
                  {step.text}
                  {step.note ? <span className="text-ink-muted"> · {step.note}</span> : null}
                </span>
                <span className="sr-only">{t(`team.task.step.${step.state ?? "pending"}` as StringKey)}</span>
              </li>
            ))}
          </ol>
        </section>
      ) : null}
      {point ? (
        <section aria-label={t("team.task.checkpoint")} className="flex flex-col gap-1">
          <h4 className="flex items-center gap-2 text-ink-muted">{t("team.task.checkpoint")}<span className="tabular-nums">{relative(point.time)}</span></h4>
          <p className="whitespace-pre-wrap break-words text-ink-primary">{plainText(point.summary)}</p>
          {point.next_steps?.length ? <p className="text-ink-secondary">{t("team.task.checkpointNext", { steps: point.next_steps.join("; ") })}</p> : null}
          {point.automatic ? <p className="text-ink-muted">{t("team.task.checkpointAuto")}</p> : null}
        </section>
      ) : null}
    </div>
  );
}

/** All of a task: what it asks for, its plan, budget, record and controls. Behind Details on its
 *  right-click menu, since its chat shows the work itself (2026-12-26). */
export function TaskDetail({ task }: { task: TeamTask }) {
  const view = useTeamTask(task.id);
  const name = useAgentName();
  const note = useNoteOnTask();
  const cancel = useCancelTask();
  const retry = useRetryTask();
  const pause = usePauseTask();
  const resume = useResumeTask();
  const carryOn = useContinueTask();
  const relative = useRelativeTime();
  const [text, setText] = useState("");
  const who = (id: string) => (id === "person" ? t("team.person") : name(id));
  const shown = view.data?.task ?? task;
  return (
    <div className="flex flex-col gap-3 text-sm">
      <dl className="grid grid-cols-1 gap-1 md:grid-cols-4">
        <dt className="text-ink-muted">{t("team.task.expected")}</dt>
        <dd className="text-ink-primary md:col-span-3">{shown.expected_output}</dd>
        <dt className="text-ink-muted">{t("team.task.done")}</dt>
        <dd className="text-ink-primary md:col-span-3">{shown.done_criteria}</dd>
        {shown.references.length ? <><dt className="text-ink-muted">{t("team.task.references")}</dt><dd className="text-ink-primary md:col-span-3">{shown.references.join(", ")}</dd></> : null}
        {HELD.has(shown.state) && shown.held_because ? <><dt className="text-ink-muted">{t("team.task.held")}</dt><dd className="text-ink-primary md:col-span-3">{shown.held_because}</dd></> : null}
        <dt className="text-ink-muted">{t("team.task.budget")}</dt>
        <dd className="tabular-nums text-ink-primary md:col-span-3">{shown.budget_tokens ? t("team.task.budgetValue", { used: (shown.tokens_used ?? 0).toLocaleString(), budget: shown.budget_tokens.toLocaleString() }) : t("team.task.todayOnly", { used: (shown.tokens_used ?? 0).toLocaleString() })}</dd>
        {shown.long_running ? <><dt className="text-ink-muted">{t("team.task.today")}</dt><dd className="tabular-nums text-ink-primary md:col-span-3">{shown.daily_budget_tokens ? t("team.task.todayValue", { used: (shown.tokens_today ?? 0).toLocaleString(), budget: shown.daily_budget_tokens.toLocaleString() }) : t("team.task.todayOnly", { used: (shown.tokens_today ?? 0).toLocaleString() })}</dd></> : null}
        {shown.outcome ? <><dt className="text-ink-muted">{t("team.task.outcome")}</dt><dd className="break-words text-ink-primary md:col-span-3">{plainText(shown.outcome)}</dd></> : null}
        {shown.evidence?.length ? <><dt className="text-ink-muted">{t("team.task.evidence")}</dt><dd className="text-ink-primary md:col-span-3">{shown.evidence.join(", ")}</dd></> : null}
        {shown.failure ? <><dt className="text-ink-muted">{t("team.task.why")}</dt><dd className="text-status-danger md:col-span-3">{t(`team.failure.${shown.failure}` as StringKey)}</dd></> : null}
      </dl>
      <PlanAndCheckpoint task={shown} />
      {view.data?.children.length ? (
        <section aria-label={t("team.task.subagents")} className="flex flex-col gap-1">
          <h4 className="text-ink-muted">{t("team.task.subagents")}</h4>
          <ul className="flex flex-col gap-1">
            {view.data.children.map((child) => (
              <li key={child.id} className="flex flex-wrap items-center gap-2">
                <span className="min-w-0 flex-1 truncate text-ink-primary">{t("work.now", { agent: name(child.owner), now: child.objective })}</span>
                <Badge tone={TASK_TONE[child.state] ?? "neutral"}>{t(`team.state.${child.state}` as StringKey)}</Badge>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {view.data?.messages.length ? (
        <ol aria-label={t("team.task.thread")} className="flex flex-col gap-2 border-l border-line-subtle pl-3">
          {view.data.messages.map((message) => (
            <li key={message.id} className="flex flex-col gap-px">
              <span className="flex flex-wrap items-center gap-2 text-ink-muted">
                <span className="font-medium text-ink-secondary">{who(message.sender)}</span>
                <Badge>{t(`team.kind.${message.kind}` as StringKey)}</Badge>
                <span className="tabular-nums">{relative(message.time)}</span>
                {message.untrusted ? <Badge tone="warning">{t("agentChannel.untrusted")}</Badge> : null}
              </span>
              <p className="break-words text-ink-primary">{message.text}</p>
            </li>
          ))}
        </ol>
      ) : null}
      {OPEN.has(shown.state) ? (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); note.mutate({ id: task.id, text }, { onSuccess: () => setText("") }); }}>
          <div className="min-w-0 flex-1">
            <Field label={t("team.task.note", { agent: name(shown.owner) })}>{(control) => <Input {...control} value={text} onChange={(event) => setText(event.target.value)} maxLength={2000} />}</Field>
          </div>
          <Button type="submit" loading={note.isPending} disabled={!text.trim()}>{t("team.task.send")}</Button>
          {shown.long_running && CONTINUABLE.has(shown.state) ? <Button variant="primary" loading={carryOn.isPending} disabled={!text.trim()} onClick={() => carryOn.mutate({ id: task.id, note: text }, { onSuccess: () => setText("") })}>{t("team.task.continue")}</Button> : null}
        </form>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {["blocked", "failed", "rejected"].includes(shown.state) && !shown.long_running ? <Button loading={retry.isPending} onClick={() => retry.mutate({ id: task.id })}>{t("team.task.retry")}</Button> : null}
        {(shown.long_running || shown.subagent) && PAUSABLE.has(shown.state) ? <Button loading={pause.isPending} onClick={() => pause.mutate({ id: task.id })}><Icon name="pause" className="h-4 w-4" />{t("team.task.pause")}</Button> : null}
        {HELD.has(shown.state) && shown.state !== "waiting_event" ? <Button loading={resume.isPending} onClick={() => resume.mutate({ id: task.id })}><Icon name="retry" className="h-4 w-4" />{t("team.task.resume")}</Button> : null}
        {OPEN.has(shown.state) ? <Button variant="danger" loading={cancel.isPending} onClick={() => cancel.mutate({ id: task.id })}>{t(shown.long_running ? "team.task.stop" : "team.task.cancel")}</Button> : null}
      </div>
    </div>
  );
}
