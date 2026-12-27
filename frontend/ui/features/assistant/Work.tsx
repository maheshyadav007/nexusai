"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import type { TeamMessage, TeamTask } from "@/ui/client/contracts.generated";
import { useWhen } from "@/ui/client/format";
import { useSession, useSessions } from "@/ui/client/sessions";
import type { WorkState } from "@/ui/client/workRows";
import { useAgentCards, useCancelTask, usePauseTask, useResumeTask, useRetryTask, useTeamTask } from "@/ui/client/work";
import { TaskDetail } from "@/ui/features/agent/TaskDetail";
import { Dialog } from "@/ui/primitives/Dialog";
import { LiveDot } from "@/ui/primitives/LiveDot";
import { Mascot } from "@/ui/primitives/Mascot";
import type { MenuItem } from "@/ui/primitives/Menu";
import type { MarkState } from "@/ui/primitives/StateMark";
import { t, type StringKey } from "@/ui/strings";
import { useAssistantIfAny } from "./AssistantProvider";
import { Markdown } from "./Markdown";
import { fullChatPath } from "./newChat";
import { SessionMessage } from "./SessionMessage";

// What work agents hand each other shares wherever it shows: its menu, its states, and
// what's said in an agent's own chat. The lines themselves are in SessionLines.tsx.

const HERE = "person";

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

export function Dots() {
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
      <Dialog title={task.title} shape="drawer" open={open} onOpenChange={setOpen}>
        <div className="quiet-scroll min-h-0 flex-1 overflow-y-auto"><TaskDetail task={task} /></div>
      </Dialog>
    ),
  };
}

/** What a state is called where it isn't simply working, waiting or done. */
export const STATE_WORDS = {
  paused: "work.state.paused",
  stopped: "work.state.stopped",
  notAccepted: "work.state.notAccepted",
  canceled: "work.state.canceled",
} as const satisfies Partial<Record<WorkState, StringKey>>;
export const MARK: Readonly<Record<WorkState, MarkState>> = { asks: "asks", working: "working", next: "next", done: "done", paused: "next", stopped: "stopped", notAccepted: "stopped", canceled: "stopped" };

/** Whoever gave the work: the title of their session, their agent, and the way there. */
export interface Giver { name?: string | undefined; agent: string; onOpen?: (() => void) | undefined }

/** What this chat's agent wrote and sent to the session that gave it the work: its own words, so
 *  never in a box, with the arc under them to say where they went. */
export function SentUp({ giver, children }: { giver: Giver; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col">
      {children}
      <SessionMessage way="out" name={giver.name || giver.agent} side={giver.name ? <span className="shrink-0 text-sm text-ink-muted">{giver.agent}</span> : null} onOpen={giver.onOpen} />
    </div>
  );
}

/** What was said on the task that the chat doesn't show already: by whoever gave it, a message from
 *  their session, or by its own agent, in its own words.
 *  It stands whole here, since this is where a press on its one line leads. `closed`: sent back for
 *  the last time, so nothing follows. */
export function Said({ message, owner, giver, closed = false }: { message: TeamMessage; owner: string; giver?: Giver | undefined; closed?: boolean }) {
  const card = useAgentCard()(message.sender);
  const when = useWhen();
  if (message.sender === HERE) {
    return (
      <div data-testid="work-said" data-sender={message.sender} className="flex flex-col items-end">
        <p className="max-w-full whitespace-pre-wrap break-words rounded-sm bg-accent-fill px-3 py-2 text-md text-accent-fillOn">{message.text}</p>
      </div>
    );
  }
  const words = <Markdown text={message.text} sources={[]} />;
  const agent = card?.name ?? message.sender;
  const did = message.kind === "reject" ? t(closed ? "trigger.closed" : "trigger.sentBack", { agent }) : agent;
  return (
    <article data-testid="work-said" data-sender={message.sender}>
      {message.sender === owner ? (giver ? <SentUp giver={giver}>{words}</SentUp> : words) : (
        <SessionMessage way="in" name={giver?.name || agent} side={<span className="shrink-0 text-sm tabular-nums text-ink-muted">{giver?.name || did !== agent ? `${did} · ` : ""}<time dateTime={message.time}>{when(message.time)}</time></span>} onOpen={giver?.onOpen}>{words}</SessionMessage>
      )}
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
