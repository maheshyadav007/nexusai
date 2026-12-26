"use client";

import { useState } from "react";
import type { SessionRow, TeamTask } from "@/ui/client/contracts.generated";
import { useShortDate, useTimeOnly } from "@/ui/client/format";
import { useSessions } from "@/ui/client/sessions";
import { useTeamTask, useTeamTasks } from "@/ui/client/work";
import { AgentFace, Curve, useAgentCard, useWaitingChats, useWorkMenu, workState, type WorkState } from "@/ui/features/assistant/Work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { stepNow } from "@/ui/features/assistant/ThinkingTrace";
import { groupSessions } from "@/ui/features/sessions/sessionGroups";
import { Button } from "@/ui/primitives/Button";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { ListGroup } from "@/ui/primitives/List";
import { LiveDot } from "@/ui/primitives/LiveDot";
import { Pressable } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t, type StringKey } from "@/ui/strings";

/** One line of the list: work an agent was given, or a chat of its own that nobody gave it. */
type Row = { key: string; time: string; state: WorkState; agent: string; title: string; session: string | null; task?: TeamTask; team: readonly TeamTask[] };

// The finished ones are a long tail: the newest show, the rest a click away.
const DONE_SHOWN = 20;
const DONE = new Set<WorkState>(["done", "stopped", "notAccepted", "canceled"]);
const LABEL: Readonly<Record<WorkState, StringKey>> = { asks: "work.needsAnswer", working: "work.working", done: "work.finished", paused: "work.state.paused", stopped: "work.state.stopped", notAccepted: "work.state.notAccepted", canceled: "work.state.canceled" };

const chatState = (row: SessionRow): WorkState => (row.status === "waiting" ? "asks" : row.status === "running" || row.status === "queued" ? "working" : row.status === "failed" ? "stopped" : "done");

function Now({ row }: { row: Row }) {
  // Its latest step matters only while it works.
  const step = useTeamTask(row.task && row.state === "working" ? row.task.id : null).data?.steps?.at(-1)?.tool;
  if (row.state === "asks") return <span className="flex items-center gap-2 font-medium text-agent-waiting"><LiveDot tone="waiting" />{t("work.needsAnswer")}</span>;
  if (row.state === "working") return <span className="flex min-w-0 items-center gap-2"><LiveDot /><span className="truncate">{step ? stepNow(step) : t("work.working")}</span></span>;
  return <span>{t(LABEL[row.state])}</span>;
}

function WorkRow({ row }: { row: Row }) {
  const assistant = useAssistant();
  const cardOf = useAgentCard();
  const time = useTimeOnly();
  const day = useShortDate();
  const menu = useWorkMenu(row.task);
  const open = () => { if (row.session) assistant.openSession(row.session); };
  const current = row.session !== null && assistant.open && assistant.session === row.session;
  const today = new Date(row.time).toDateString() === new Date().toDateString();
  return (
    <li data-testid="work-row" data-state={row.state}>
      {menu.dialog}
      <ContextMenu items={menu.items}>
        <Pressable onClick={open} aria-current={current || undefined} className={`focus-ring flex w-full items-start gap-3 rounded-lg px-3 py-2 text-left transition-colors duration-fast hover:bg-hover ${current ? "bg-selected" : ""}`}>
          <AgentFace id={row.agent} size="md" />
          <span className="flex min-w-0 flex-1 flex-col">
            <span className="truncate text-md text-ink-primary">{row.title}</span>
            <span className="flex min-w-0 items-center gap-1 text-sm text-ink-muted"><span className="shrink-0">{cardOf(row.agent)?.name}</span><span aria-hidden>·</span><Now row={row} /></span>
            {row.team.length ? (
              <span data-testid="work-team" className="mt-1 flex items-center gap-2 text-sm text-ink-muted">
                <Curve />
                <span className="flex shrink-0 items-center gap-1">{row.team.map((one) => <AgentFace key={one.id} id={one.owner} />)}</span>
                {t("work.done", { done: row.team.filter((one) => workState(one) === "done").length, total: row.team.length })}
              </span>
            ) : null}
          </span>
          <time dateTime={row.time} className="shrink-0 text-sm tabular-nums text-ink-muted">{today ? time(row.time) : day(row.time)}</time>
        </Pressable>
      </ContextMenu>
    </li>
  );
}

/** All the agents' work by what it needs: the person first, then what's going, then what's done.
 *  A team's parts are inside the chat of the one leading them, so only whole pieces are listed. */
export function WorkList() {
  const tasks = useTeamTasks(false);
  const sessions = useSessions("");
  const waiting = useWaitingChats();
  const [all, setAll] = useState(false);
  if (tasks.isPending || sessions.isPending) return <Skeleton className="m-6 h-6" />;
  if (tasks.isError || sessions.isError) return <div className="p-6"><ErrorState title={t("work.error")} onRetry={() => { void tasks.refetch(); void sessions.refetch(); }} /></div>;
  const given = tasks.data.tasks;
  const known = new Set(given.map((task) => task.id));
  const taken = new Set(given.map((task) => task.owner_session));
  const groups = groupSessions(sessions.data.sessions);
  const rows: Row[] = [
    ...given.filter((task) => !task.parent || !known.has(task.parent)).map((task) => {
      const team = given.filter((one) => one.parent === task.id).reverse();
      const asks = waiting(task.owner_session) || team.some((one) => waiting(one.owner_session));
      return { key: `task-${task.id}`, time: task.updated, state: workState(task, asks), agent: task.owner, title: task.objective, session: task.owner_session ?? null, task, team };
    }),
    ...[...groups.agents, ...groups.waiting.filter((row) => row.agent !== "session")].filter((row) => !taken.has(row.id)).map((row) => ({ key: row.id, time: row.updated, state: chatState(row), agent: row.agent, title: row.title, session: row.id, team: [] })),
  ].sort((a, b) => b.time.localeCompare(a.time));
  const asking = rows.filter((row) => row.state === "asks");
  const going = rows.filter((row) => row.state === "working" || row.state === "paused");
  const done = rows.filter((row) => DONE.has(row.state));
  if (!rows.length) return <EmptyState icon="agent" title={t("work.empty")} />;
  return (
    <div data-testid="work-list" className="flex flex-col gap-6">
      {asking.length ? <ListGroup title={t("sessions.waitingOnYou")} detail={String(asking.length)} tone="waiting">{asking.map((row) => <WorkRow key={row.key} row={row} />)}</ListGroup> : null}
      {going.length ? <ListGroup title={t("work.working")} detail={String(going.length)}>{going.map((row) => <WorkRow key={row.key} row={row} />)}</ListGroup> : null}
      {done.length ? (
        <div className="flex flex-col items-start gap-2">
          <div className="w-full"><ListGroup title={t("work.finished")} detail={String(done.length)}>{(all ? done : done.slice(0, DONE_SHOWN)).map((row) => <WorkRow key={row.key} row={row} />)}</ListGroup></div>
          {!all && done.length > DONE_SHOWN ? <Button variant="quiet" onClick={() => setAll(true)}>{t("work.showAll")}</Button> : null}
        </div>
      ) : null}
    </div>
  );
}
