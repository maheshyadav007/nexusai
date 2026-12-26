"use client";

import NextLink from "next/link";
import { useState } from "react";
import type { AgentCard, TeamTask } from "@/ui/client/contracts.generated";
import { useRelativeTime } from "@/ui/client/format";
import { useAgentCards, useAgentName, useCancelTask, useContinueTask, useNoteOnTask, usePauseTask, useRenameAgent, useResetAgentName, useResumeTask, useRetryTask, useSetMascot, useTeamTask, useTeamTasks } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { Badge } from "@/ui/primitives/Badge";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { ExpandRow } from "@/ui/primitives/ExpandRow";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { LiveDot } from "@/ui/primitives/LiveDot";
import { Icon } from "@/ui/icons";
import { t, tn, type StringKey } from "@/ui/strings";
import { plainText } from "@/ui/client/plainText";

const NOW_TONE = { idle: "idle", working: "running", waiting: "waiting", blocked: "failed", off: "idle" } as const;
function nowLine(card: AgentCard, name: (id: string) => string): string {
  const now = card.now ?? { state: "idle" };
  if (now.state === "working") return now.task_id ? t("team.now.workingOn", { task: now.task_id }) : t("team.now.working");
  if (now.state === "waiting") return t("team.now.waitingOn", { agent: name(now.waiting_on ?? "") || t("team.person"), task: now.task_id ?? "" });
  if (now.state === "blocked") return t("team.now.blocked", { task: now.task_id ?? "", reason: now.reason ?? "" });
  return t(`team.now.${now.state}` as StringKey);
}

/** A fresh face for an agent: a new seed, kept until the person asks again. */
const freshSeed = () => Math.random().toString(36).slice(2, 10);

function RenameDialog({ card }: { card: AgentCard }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(card.name);
  const [handle, setHandle] = useState(card.handle);
  const rename = useRenameAgent();
  const reset = useResetAgentName();
  const failure = (rename.error ?? reset.error)?.message;
  return (
    <Dialog
      title={t("team.rename.title", { agent: card.name })}
      description={t("team.rename.description")}
      open={open}
      onOpenChange={(next) => { setOpen(next); if (next) { setName(card.name); setHandle(card.handle); rename.reset(); reset.reset(); } }}
      trigger={<Button variant="quiet">{t("team.rename")}</Button>}
    >
      <form
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          // The promise settles even when the card re-renders with its new name, so the dialog closes.
          rename.mutateAsync({ id: card.id, name, handle: handle.replace(/^@/, "").toLowerCase() }).then(() => setOpen(false), () => undefined);
        }}
      >
        <Field label={t("team.rename.name")}>{(control) => <Input {...control} value={name} onChange={(event) => setName(event.target.value)} maxLength={40} />}</Field>
        <Field label={t("team.rename.handle")} hint={t("team.rename.handleHint")} {...(failure ? { error: failure } : {})}>
          {(control) => <Input {...control} value={handle} onChange={(event) => setHandle(event.target.value)} maxLength={24} />}
        </Field>
        <div className="flex flex-wrap items-center justify-end gap-2">
          {card.renamed && card.kind !== "yours" ? <Button type="button" variant="quiet" loading={reset.isPending} onClick={() => void reset.mutateAsync({ id: card.id }).then(() => setOpen(false), () => undefined)}>{t("team.rename.reset")}</Button> : null}
          <Button type="submit" variant="primary" loading={rename.isPending} disabled={!name.trim() || !handle.trim()}>{t("team.rename.save")}</Button>
        </div>
      </form>
    </Dialog>
  );
}

const usageOf = (card: AgentCard) => ({ tokens_today: 0, tokens_week: 0, tokens_usual_day: 0, messages_today: 0, tasks_verified: 0, tasks_rejected: 0, tasks_blocked: 0, ...card.usage });

/** What the agent is doing now, with the live signal when it's really working. */
function NowLine({ card }: { card: AgentCard }) {
  const name = useAgentName();
  const relative = useRelativeTime();
  const now = card.now ?? { state: "idle" as const };
  return (
    <span data-testid="agent-now" data-state={now.state} className="flex min-w-0 items-center gap-2 text-sm text-ink-muted">
      {now.state === "working" ? <LiveDot /> : now.state === "waiting" ? <LiveDot tone="waiting" /> : <StatusDot tone={NOW_TONE[now.state]} />}
      <span className="min-w-0 truncate">{nowLine(card, name)}{now.since && now.state !== "idle" ? ` · ${relative(now.since)}` : ""}</span>
    </span>
  );
}

function talk(card: AgentCard, assistant: ReturnType<typeof useAssistant>) {
  if (card.default) assistant.newChat();
  else assistant.talkTo(card.handle);
}


function DetailRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <>
      <dt className="text-ink-muted sm:col-span-1">{label}</dt>
      <dd className="mb-2 min-w-0 text-ink-primary sm:col-span-3 sm:mb-0">{children}</dd>
    </>
  );
}



/** Everything about the chosen agent, beside the cards, so the cards themselves stay calm. */
/** Who the agent is and what it does; the agent page's Settings tab. */
export function AgentDetail({ card }: { card: AgentCard }) {
  const name = useAgentName();
  const assistant = useAssistant();
  const mascot = useSetMascot();
  const usage = usageOf(card);
  // The person's schedules are one card on the team, so they're one entry here too.
  const yours = new Set((useAgentCards().data?.cards ?? []).filter((item) => item.kind === "yours").map((item) => item.id));
  const scheduled = card.may_assign_to.filter((id) => yours.has(id)).length;
  const gives = [...card.may_assign_to.filter((id) => !yours.has(id)).map((id) => name(id)).filter(Boolean), ...(scheduled ? [tn("team.schedules.count", scheduled)] : [])];
  const talkable = card.accepts.includes("person");
  const lead = (useAgentCards().data?.cards ?? []).find((item) => item.default);
  return (
    <div data-testid="agent-detail" className="flex flex-col gap-6">
      {/* The agent page's header shows its face, name and handle. */}
      <NowLine card={card} />
      <p className="text-md text-ink-secondary">{card.role}</p>
      <div className="flex flex-wrap items-center gap-2">
        {talkable ? <Button variant="primary" onClick={() => talk(card, assistant)}><Icon name="chat" className="h-4 w-4" />{t("team.talk", { agent: card.name })}</Button> : null}
        <RenameDialog card={card} />
        <Button variant="quiet" loading={mascot.isPending} onClick={() => mascot.mutate({ id: card.id, seed: freshSeed() })}>{t("team.newFace")}</Button>
      </div>
      <dl className="grid grid-cols-1 gap-x-4 gap-y-1 text-md sm:grid-cols-4 sm:gap-y-3">
        <DetailRow label={t("team.detail.job")}>{card.jobs?.length ? card.jobs.join(t("team.detail.joiner")) : card.can_do.join(t("team.detail.joiner"))}</DetailRow>
        <DetailRow label={t("team.detail.starts")}>
          <span className="flex flex-col gap-2">
            {card.starts?.length ? (
              <span className="flex flex-wrap gap-2">
                {card.starts.map((start) => (
                  <NextLink key={start.key} href="/agent/schedules" className="focus-ring rounded-full border border-line-subtle bg-surface-sunken px-2 py-1 text-sm text-ink-secondary transition-colors duration-fast hover:border-line-strong">
                    {t(`team.start.${start.key}` as StringKey, { time: start.time ?? "" })}
                  </NextLink>
                ))}
              </span>
            ) : null}
            <span className="text-ink-secondary">{card.default ? t("team.detail.talkedTo") : t("team.detail.handedWork", { lead: lead?.name ?? "" })}</span>
          </span>
        </DetailRow>
        {card.reads_untrusted_mail ? <DetailRow label={t("team.detail.cannot")}>{t("team.detail.untrusted")}</DetailRow> : null}
        <DetailRow label={t("team.detail.skills")}>
          {card.skills?.length ? <span className="flex flex-wrap gap-2">{card.skills.map((skill) => <Badge key={skill}>{skill}</Badge>)}</span> : <span className="text-ink-muted">{t("team.detail.none")}</span>}
        </DetailRow>
        <DetailRow label={t("team.detail.from")}>{card.plugin ? t("team.detail.builtIn", { plugin: card.plugin }) : t("team.detail.yours")}</DetailRow>
      </dl>
      <section className="flex flex-col gap-2">
        <h2 className="text-sm font-medium text-ink-muted">{t("team.work")}</h2>
        <p className="text-md text-ink-secondary">{t("team.usage.recordLine", { verified: usage.tasks_verified, rejected: usage.tasks_rejected, blocked: usage.tasks_blocked })}</p>
        <p className="text-md text-ink-secondary">{gives.length ? t("team.givesTo", { agents: gives.join(", ") }) : t("team.givesNone")}</p>
        {usage.tokens_usual_day ? <p className="text-sm text-ink-muted">{t("team.usage.usual", { count: usage.tokens_usual_day.toLocaleString() })}</p> : null}
      </section>
    </div>
  );
}
