"use client";

import { useState } from "react";
import type { TeamTask } from "@/ui/client/contracts.generated";
import { useTimeOnly } from "@/ui/client/format";
import { useAgentCards, useTeamTask } from "@/ui/client/work";
import { Icon, type IconName } from "@/ui/icons";
import { LiveDot } from "@/ui/primitives/LiveDot";
import { Reveal, Turn } from "@/ui/primitives/Motion";
import { Pressable } from "@/ui/primitives/Pressable";
import { t, type StringKey } from "@/ui/strings";
import { useAssistantIfAny } from "./AssistantProvider";
import { isFinished, saidNotDone, type ToolPart } from "./parts";
import { plainText } from "@/ui/client/plainText";
import { history, type HistoryEntry, type Mark } from "./handoffHistory";

// team_assign names the task it gave, whether it says it was given or brings back the report.
const TASK = /\btask (\d+)\b/i;

type Shown = { live?: "running" | "waiting"; icon?: IconName; tone: string; label: StringKey; breathes?: boolean };

// Where a task is now, on its one line (2026-11-29). Colour never carries it alone: there's a word too.
const STATES: Readonly<Record<string, Shown>> = {
  handing: { live: "running", tone: "text-agent-running", label: "handoff.state.handing", breathes: true },
  queued: { tone: "text-ink-muted", label: "handoff.state.queued" },
  working: { live: "running", tone: "text-agent-running", label: "handoff.state.working", breathes: true },
  input_required: { live: "waiting", tone: "text-agent-waiting", label: "handoff.state.asked" },
  blocked: { icon: "error", tone: "text-agent-waiting", label: "handoff.state.paused" },
  reported: { live: "running", tone: "text-agent-running", label: "handoff.state.reported" },
  verified: { icon: "check", tone: "text-agent-done", label: "handoff.state.checked" },
  rejected: { icon: "error", tone: "text-agent-failed", label: "handoff.state.rejected" },
  failed: { icon: "error", tone: "text-agent-failed", label: "handoff.state.stopped" },
  canceled: { icon: "error", tone: "text-ink-muted", label: "handoff.state.canceled" },
  refused: { icon: "error", tone: "text-agent-failed", label: "handoff.state.notGiven" },
};

// Each time the agent came back, as one sign on the row and a word inside it.
const MARK_TONE: Readonly<Record<Mark, string>> = {
  accepted: "text-agent-done",
  sentBack: "text-status-warning",
  more: "text-ink-secondary",
  notAccepted: "text-agent-failed",
  checking: "text-ink-muted",
  question: "text-agent-waiting",
  stopped: "text-agent-failed",
};


// Which hand-overs the person opened. The chat redraws its messages when the task changes, and
// a card that closed itself then would hide what they were reading.
const OPENED = new Set<string>();

/** One thing that happened to the task, on one line with its time (2026-11-29): what's going
 *  on, not the details. Reports, steps and reasons in full are in the agent's own chat. */
function Happened({ entry, giver, time }: { entry: HistoryEntry; giver: string; time: (value: string) => string }) {
  const line = (tone: string, text: string, when: string | null, testid?: string) => (
    <li data-testid={testid} className="flex min-w-0 items-baseline justify-between gap-2">
      <span className={`min-w-0 truncate ${tone}`} title={text}>{text}</span>
      {when ? <span className="shrink-0 tabular-nums text-ink-muted">{time(when)}</span> : null}
    </li>
  );
  switch (entry.kind) {
    case "handed":
      return line("text-ink-secondary", t("handoff.handed"), entry.time);
    case "work":
      return entry.to === null ? line("text-agent-running", t("handoff.work.live"), null) : null;
    case "report":
      return line(MARK_TONE[entry.mark], `${t(`handoff.mark.${entry.mark}` as StringKey)} ${t("handoff.reported")}`, entry.time, "handoff-report");
    case "asked":
      return line(MARK_TONE.question, `${t("handoff.mark.question")} ${t("handoff.asked", { text: plainText(entry.text) })}`, entry.time);
    case "answered":
      return line("text-ink-secondary", t("handoff.answered", { giver }), entry.time);
    case "sentBack":
      return line("text-status-warning", t("handoff.sentBack", { giver, text: plainText(entry.text) }), entry.time, "handoff-sent-back");
    case "more":
      return line("text-ink-secondary", t("handoff.more", { giver, text: plainText(entry.text) }), entry.time);
    case "checked":
      return line("text-agent-done", t("handoff.checkedBy", { giver }), entry.time);
    case "notAccepted":
      return line("text-agent-failed", t("handoff.notAccepted", { giver, text: plainText(entry.text) }), entry.time);
    case "canceled":
      return line("text-ink-muted", t("handoff.canceled"), entry.time);
    case "stopped":
      return line("text-agent-failed", entry.text ? t("handoff.stoppedWhy", { text: plainText(entry.text) }) : t("handoff.state.stopped"), null);
  }
}

/** A hand-over as one row where it was given (2026-11-29): the agent, the task, where it is now,
 *  and a mark for each time the agent came back. Opening it shows, one line each, what happened
 *  to the task in order; the agent's own chat (Open the run) has the details. */
export function HandoffCard({ part }: { part: ToolPart }) {
  const [open, setShown] = useState(() => OPENED.has(part.toolCallId));
  const setOpen = (change: (value: boolean) => boolean) =>
    setShown((value) => {
      const next = change(value);
      if (next) OPENED.add(part.toolCallId);
      else OPENED.delete(part.toolCallId);
      return next;
    });
  const assistant = useAssistantIfAny();
  const time = useTimeOnly();
  const cards = useAgentCards().data?.cards ?? [];
  const input = part.input ?? {};
  const to = String(input.to ?? "").replace(/^@/, "");
  const card = cards.find((item) => item.handle === to || item.id === to);
  const output = typeof part.output === "string" ? part.output : null;
  const given = output && !saidNotDone(output) ? TASK.exec(output) : null;
  const task = useTeamTask(given ? Number(given[1]) : null).data;
  const row = task?.task;
  const refused = part.state === "output-denied" || part.state === "output-error" || saidNotDone(output);
  const state = refused ? "refused" : !isFinished(part) || !row ? "handing" : row.state;
  const shown = STATES[state] ?? STATES.queued!;
  const objective = String(input.objective ?? "");
  const giver = cards.find((item) => item.id === row?.assigner)?.name ?? "";
  const { entries, marks } = row && task ? history(row, task.messages, task.steps ?? []) : { entries: [], marks: [] };
  const trail = marks.filter((mark) => mark !== "checking");
  return (
    <div data-testid="handoff-card" data-state={state}>
      {/* A line across the chat where work leaves it; a click shows what happened to it. */}
      <Pressable aria-expanded={open} onClick={() => setOpen((value) => !value)} className="focus-ring flex w-full items-center gap-3 rounded-md py-1 text-left text-sm transition-colors duration-fast hover:bg-hover">
        <span aria-hidden className="h-px w-5 shrink-0 grow bg-line-subtle" />
        <span className="flex min-w-0 items-center gap-2">
          {shown.live ? <LiveDot tone={shown.live} /> : shown.icon ? <Icon name={shown.icon} className={`h-3 w-3 shrink-0 ${shown.tone}`} /> : <Icon name="sent" className="h-3 w-3 shrink-0 text-ink-muted" />}
          <span className="shrink-0 text-ink-secondary">{card?.name ?? to}</span>
          <span className="min-w-0 truncate text-ink-muted">{objective}</span>
          <span className={`shrink-0 ${shown.tone} ${shown.breathes ? "animate-working motion-reduce:animate-none" : ""}`}>· {t(shown.label)}</span>
          {trail.length ? (
            <span data-testid="handoff-trail" aria-label={trail.map((mark) => t(`handoff.markSaid.${mark}` as StringKey)).join(", ")} className="shrink-0 tabular-nums">
              {trail.map((mark, index) => <span key={index} aria-hidden className={MARK_TONE[mark]}>{t(`handoff.mark.${mark}` as StringKey)}</span>)}
            </span>
          ) : null}
          <Turn open={open}>
            <Icon name="chevronRight" className="h-3 w-3 text-ink-faint" />
          </Turn>
        </span>
        <span aria-hidden className="h-px w-5 shrink-0 grow bg-line-subtle" />
      </Pressable>
      <Reveal open={open}>
        <div className="ml-3 mt-2 flex flex-col gap-2 border-l border-line-subtle py-1 pl-3 text-sm">
          {refused && output ? <p className="text-status-danger">{output}</p> : null}
          {part.errorText ? <p className="text-status-danger">{part.errorText}</p> : null}
          {entries.length ? <ol data-testid="handoff-history" className="flex flex-col gap-1">{entries.map((entry, index) => <Happened key={index} entry={entry} giver={giver} time={time} />)}</ol> : null}
          <div className="flex flex-wrap items-center gap-4">
            {row?.owner_session && assistant ? <Pressable onClick={() => assistant.openSession(row.owner_session as string)} className="focus-ring rounded-sm text-accent-default underline-offset-2 hover:underline">{t("handoff.openRun")}</Pressable> : null}
          </div>
        </div>
      </Reveal>
    </div>
  );
}

/** Above the message box while hand-overs from this chat are still going, so it never looks idle. */
export function TeamWorkingLine({ tasks }: { tasks: readonly TeamTask[] }) {
  const cards = useAgentCards().data?.cards ?? [];
  if (!tasks.length) return null;
  const owners = [...new Set(tasks.map((task) => task.owner))];
  const name = cards.find((card) => card.id === owners[0])?.name ?? owners[0] ?? "";
  const waiting = tasks.every((task) => task.state === "input_required");
  return (
    <p data-testid="team-working" role="status" className="flex items-center gap-2 px-1 text-sm text-ink-muted">
      <LiveDot tone={waiting ? "waiting" : "running"} />
      {owners.length === 1 ? t(tasks.length === 1 ? "handoff.working.one" : "handoff.working.many", { agent: name, count: tasks.length }) : t("handoff.working.team", { count: tasks.length })}
    </p>
  );
}
