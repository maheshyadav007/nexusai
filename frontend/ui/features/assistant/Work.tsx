"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import type { TeamMessage, TeamTask } from "@/ui/client/contracts.generated";
import { useTimeOnly } from "@/ui/client/format";
import { useSession, useSessions } from "@/ui/client/sessions";
import { useAgentCards, useCancelTask, usePauseTask, useResumeTask, useRetryTask, useTeamTask, useTeamTasks } from "@/ui/client/work";
import { TaskDetail } from "@/ui/features/agent/TaskDetail";
import { Icon } from "@/ui/icons";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { Dialog } from "@/ui/primitives/Dialog";
import { LiveDot } from "@/ui/primitives/LiveDot";
import { Mascot } from "@/ui/primitives/Mascot";
import type { MenuItem } from "@/ui/primitives/Menu";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";
import { useAssistantIfAny } from "./AssistantProvider";
import { Markdown } from "./Markdown";
import { fullChatPath } from "./newChat";
import { saidNotDone, type ToolPart } from "./parts";
import { stepNow } from "./ThinkingTrace";

// Work agents hand each other, as Mahesh picked it (picture 7, 2026-12-26): no line joins the
// pieces; each has its own soft curve and one light line, and a click goes into that agent's chat.

// team_assign names the task it gave, whether it says it was given or brings back the report.
const TASK = /\btask (\d+)\b/i;
const HERE = "person";

export type WorkState = "asks" | "working" | "done" | "paused" | "stopped" | "notAccepted" | "canceled";
const STATES: Readonly<Record<string, WorkState>> = {
  queued: "working",
  working: "working",
  waiting_event: "working",
  input_required: "asks",
  reported: "done",
  verified: "done",
  blocked: "stopped",
  failed: "stopped",
  rejected: "notAccepted",
  canceled: "canceled",
  paused: "paused",
  waiting_budget: "paused",
};
/** Where a piece of work is. Its agent waiting for a click in its own chat asks too. */
export const workState = (task: Pick<TeamTask, "state">, waiting = false): WorkState => (waiting ? "asks" : (STATES[task.state] ?? "working"));

export function useAgentCard() {
  const cards = useAgentCards().data?.cards ?? [];
  return (id: string) => cards.find((card) => card.id === id);
}

/** Whether an agent's own chat waits for the person's answer or approval. */
export function useWaitingChats(): (session: string | null | undefined) => boolean {
  const rows = useSessions("").data?.sessions ?? [];
  return (session) => Boolean(session) && rows.some((row) => row.id === session && row.status === "waiting");
}

/** Goes to a chat the way the person is reading: in the panel, or on the full page. */
export function useOpenChat(full: boolean): ((session: string) => void) | null {
  const assistant = useAssistantIfAny();
  const router = useRouter();
  if (!assistant) return null;
  return (session) => (full ? router.push(fullChatPath(session)) : assistant.openSession(session));
}

export function AgentFace({ id, size = "sm" }: { id: string; size?: "sm" | "md" }) {
  const card = useAgentCard()(id);
  return card ? <Mascot seed={card.mascot.seed} shape={card.mascot.style} name={card.name} size={size} /> : null;
}

/** One short curve: down from a message to the work it started, or up from an answer to the work
 *  it came from. */
export function Curve({ up = false }: { up?: boolean }) {
  return (
    <svg aria-hidden viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" className={`h-4 w-4 shrink-0 text-ink-faint ${up ? "translate-y-1" : "-translate-y-1"}`}>
      <path d={up ? "M1 14C1 7 6 2.5 15 2.5" : "M1 2C1 9 6 13.5 15 13.5"} />
    </svg>
  );
}

function Dots() {
  return (
    <span aria-hidden className="flex shrink-0 animate-working items-center gap-1 pl-1 motion-reduce:animate-none">
      <span className="h-1 w-1 rounded-full bg-ink-secondary" />
      <span className="h-1 w-1 rounded-full bg-ink-muted" />
      <span className="h-1 w-1 rounded-full bg-ink-faint" />
    </span>
  );
}

const PAUSABLE = new Set(["queued", "working", "input_required", "blocked", "waiting_event"]);
const RETRYABLE = new Set(["blocked", "failed", "rejected"]);
const CLOSED = new Set(["verified", "rejected", "failed", "canceled"]);

/** What can be done with a piece of work, wherever it shows. */
export function useWorkMenu(task: TeamTask | undefined): { items: MenuItem[]; dialog: ReactNode } {
  const [open, setOpen] = useState(false);
  const pause = usePauseTask();
  const resume = useResumeTask();
  const retry = useRetryTask();
  const cancel = useCancelTask();
  if (!task) return { items: [], dialog: null };
  const id = { id: task.id };
  const items: MenuItem[] = [
    ...((task.long_running || task.subagent) && PAUSABLE.has(task.state) ? [{ id: "pause", label: t("team.task.pause"), icon: "pause" as const, onSelect: () => pause.mutate(id) }] : []),
    ...(task.state === "paused" || task.state === "waiting_budget" ? [{ id: "resume", label: t("team.task.resume"), icon: "retry" as const, onSelect: () => resume.mutate(id) }] : []),
    ...(RETRYABLE.has(task.state) && !task.long_running ? [{ id: "retry", label: t("team.task.retry"), icon: "retry" as const, onSelect: () => retry.mutate(id) }] : []),
    { id: "details", label: t("work.menu.details"), icon: "file", onSelect: () => setOpen(true) },
    ...(CLOSED.has(task.state) ? [] : [{ id: "stop", label: t("team.task.stop"), icon: "stop" as const, danger: true, divider: true, onSelect: () => cancel.mutate(id) }]),
  ];
  return {
    items,
    dialog: (
      <Dialog title={task.objective} shape="drawer" open={open} onOpenChange={setOpen}>
        <div className="quiet-scroll min-h-0 flex-1 overflow-y-auto"><TaskDetail task={task} /></div>
      </Dialog>
    ),
  };
}

const SAID: Readonly<Record<Exclude<WorkState, "asks" | "working" | "done">, "work.state.paused" | "work.state.stopped" | "work.state.notAccepted" | "work.state.canceled">> = {
  paused: "work.state.paused",
  stopped: "work.state.stopped",
  notAccepted: "work.state.notAccepted",
  canceled: "work.state.canceled",
};

/** Whose it is and where it is now, in a few grey words after its title. */
function Whose({ name, state, step }: { name: string; state: WorkState; step?: string | undefined }) {
  if (state === "asks") return <span className="shrink-0 text-sm text-agent-waiting">{t("work.asks", { agent: name })}</span>;
  const now = state === "working" ? step : state === "done" ? undefined : t(SAID[state]);
  return (
    <span className="flex shrink-0 items-center gap-1 text-sm text-ink-muted">
      {now ? t("work.now", { agent: name, now }) : name}
      {state === "working" ? <Dots /> : null}
      {state === "done" ? <><Icon name="check" className="h-3 w-3" /><span className="sr-only">{t("work.finished")}</span></> : null}
    </span>
  );
}

function WorkLine({ part, chat, full }: { part: ToolPart; chat: string; full: boolean }) {
  const cardOf = useAgentCard();
  const cards = useAgentCards().data?.cards ?? [];
  const waiting = useWaitingChats();
  const open = useOpenChat(full);
  const to = String(part.input?.to ?? "").replace(/^@/, "");
  const output = typeof part.output === "string" ? part.output : null;
  const refused = part.state === "output-denied" || part.state === "output-error" || saidNotDone(output);
  const given = output && !refused ? TASK.exec(output) : null;
  // While the call still waits for a quick result it has said nothing, but the task is there.
  const known = (useTeamTasks(false).data?.tasks ?? []).find((one) => one.assigner_session === chat && one.tool_call === part.toolCallId)?.id;
  const view = useTeamTask(known ?? (given ? Number(given[1]) : null)).data;
  const task = view?.task;
  const menu = useWorkMenu(task);
  const card = task ? cardOf(task.owner) : cards.find((item) => item.handle === to || item.id === to);
  const name = card?.name ?? to;
  const title = task?.objective ?? String(part.input?.objective ?? "");
  const state: WorkState = refused ? "stopped" : task ? workState(task, waiting(task.owner_session)) : "working";
  const latest = view?.steps?.at(-1)?.tool;
  const session = task?.owner_session;
  const body = (
    <>
      <Curve />
      <span className={`min-w-0 truncate text-md ${state === "working" || state === "asks" ? "text-ink-primary" : "text-ink-secondary"}`} title={title}>{title}</span>
      {refused ? <span className="shrink-0 text-sm text-status-danger" title={part.errorText ?? output ?? ""}>{t("work.notGiven")}</span> : <Whose name={name} state={state} step={latest ? stepNow(latest) : undefined} />}
    </>
  );
  const row = "flex w-full items-center gap-2 rounded-md py-1 pl-1 text-left";
  return (
    <li data-testid="work" data-state={state}>
      {menu.dialog}
      <ContextMenu items={menu.items}>
        {session && open ? (
          <Pressable onClick={() => open(session)} className={`focus-ring ${row} transition-colors duration-fast hover:bg-hover`}>{body}</Pressable>
        ) : (
          <div className={row}>{body}</div>
        )}
      </ContextMenu>
    </li>
  );
}

/** The work one message handed out, a line each. */
export function WorkLines({ parts, chat, full }: { parts: readonly ToolPart[]; chat: string; full: boolean }) {
  return <ul data-testid="work-lines" className="-mt-1 flex flex-col gap-1">{parts.map((part) => <WorkLine key={part.toolCallId} part={part} chat={chat} full={full} />)}</ul>;
}

// The giver's wake-up is saved as "Mail agent reported task 6" (triggers.py).
const ASKED = /\basked about task \d+/;

/** Work that came back, over what its giver says about it: the same curve, turned round. */
export function Returned({ text, full }: { text: string; full: boolean }) {
  const found = TASK.exec(text);
  const task = useTeamTask(found ? Number(found[1]) : null).data?.task;
  const cardOf = useAgentCard();
  const open = useOpenChat(full);
  if (!task) return null;
  const name = cardOf(task.owner)?.name ?? "";
  const session = task.owner_session;
  const body = (
    <>
      <Curve up />
      <span className="min-w-0 truncate text-md text-ink-secondary" title={task.objective}>{task.objective}</span>
      {ASKED.test(text) ? <span className="shrink-0 text-sm text-agent-waiting">{t("work.asks", { agent: name })}</span> : <span className="shrink-0 text-sm text-ink-muted">{name}</span>}
    </>
  );
  return (
    <div data-testid="work-returned" className="-mb-2">
      {session && open ? <Pressable onClick={() => open(session)} className="focus-ring flex max-w-full items-center gap-2 rounded-md py-1 pl-1 text-left transition-colors duration-fast hover:bg-hover">{body}</Pressable> : <div className="flex items-center gap-2 py-1 pl-1">{body}</div>}
    </div>
  );
}

/** What was said on the task by someone other than the chat shows already: whoever gave it, with
 *  their face, or its own agent, whose words carry no name because this is its chat. */
export function Said({ message, owner }: { message: TeamMessage; owner: string }) {
  const card = useAgentCard()(message.sender);
  const time = useTimeOnly();
  if (message.sender === HERE) {
    return (
      <div data-testid="work-said" data-sender={message.sender} className="flex flex-col items-end">
        <p className="max-w-full whitespace-pre-wrap break-words rounded-sm bg-accent-fill px-3 py-2 text-md text-accent-fillOn">{message.text}</p>
      </div>
    );
  }
  return (
    <article data-testid="work-said" data-sender={message.sender} className={`flex flex-col gap-2 ${message.sender === owner ? "" : "pb-4"}`}>
      {message.sender === owner ? null : (
        <p className="flex items-center gap-2 text-sm text-ink-muted">
          <AgentFace id={message.sender} />
          <span className="font-medium text-ink-primary">{card?.name ?? message.sender}</span>
          <time dateTime={message.time} className="tabular-nums">{time(message.time)}</time>
        </p>
      )}
      <Markdown text={message.text} sources={[]} />
    </article>
  );
}

/** Under a question that's the person's to answer, in the asking agent's own chat. */
export function NeedsAnswer() {
  return <p data-testid="work-needs-answer" className="-mt-1 flex items-center gap-2 text-sm font-medium text-agent-waiting"><LiveDot tone="waiting" />{t("work.needsAnswer")}</p>;
}

/** The task a chat is for, if an agent was given one. */
export function useChatTask(session: string | null) {
  const task = useSession(session ?? "").data?.task ?? null;
  return useTeamTask(task).data;
}

/** Whose chat this is, with the way back up: one step, to the chat that gave the work. */
export function WorkHeader({ task, full = false }: { task: TeamTask; full?: boolean }) {
  const cardOf = useAgentCard();
  const open = useOpenChat(full);
  const menu = useWorkMenu(task);
  const up = task.assigner === HERE ? null : task.assigner_session;
  return (
    <div data-testid="work-header" className="flex min-w-0 items-center gap-2">
      {up && open ? (
        <Pressable data-testid="work-back" aria-label={t("work.back", { place: cardOf(task.assigner)?.name ?? "" })} onClick={() => open(up)} className="focus-ring flex h-control w-control shrink-0 items-center justify-center rounded-md text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary">
          <Icon name="chevronLeft" className="h-4 w-4" />
        </Pressable>
      ) : null}
      {menu.dialog}
      <ContextMenu items={menu.items}>
        <div className="flex min-w-0 items-center gap-2 rounded-md py-1 pr-2 text-md">
          <AgentFace id={task.owner} />
          <span data-testid="chat-agent" className="shrink-0 font-medium text-ink-primary">{cardOf(task.owner)?.name}</span>
          <span data-testid="chat-title" className="min-w-0 truncate text-ink-muted" title={task.objective}>{task.objective}</span>
        </div>
      </ContextMenu>
    </div>
  );
}
