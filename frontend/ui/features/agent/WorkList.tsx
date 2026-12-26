"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useNow } from "@/ui/client/clock";
import { plainText } from "@/ui/client/plainText";
import { useRunTime, useWhen } from "@/ui/client/format";
import { useFilesMade, useTeamTask } from "@/ui/client/work";
import { useWorkRows, workState, type WorkRow as Row, type WorkState } from "@/ui/client/workRows";
import { AgentFace, Curve, MARK, useAgentCard, useWorkMenu } from "@/ui/features/assistant/Work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { stepNow } from "@/ui/features/assistant/ThinkingTrace";
import { useOpenSource } from "@/ui/features/sources/context";
import { fileSource } from "@/ui/features/sources/kinds";
import { useNext } from "@/ui/features/planner/TaskParts";
import { taskHref, useTaskMenu } from "@/ui/features/planner/useTaskMenu";
import { Button } from "@/ui/primitives/Button";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Pressable } from "@/ui/primitives/Pressable";
import { Section } from "@/ui/primitives/Section";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { StateMark } from "@/ui/primitives/StateMark";
import { t, type StringKey } from "@/ui/strings";
import { pageOf, useRoutineActions } from "./routines/useRoutineActions";

// The finished ones are a long tail: the newest show, the rest a click away.
const DONE_SHOWN = 10;
const LABEL: Readonly<Record<WorkState, StringKey>> = { asks: "work.needsAnswer", working: "work.working", next: "work.next", done: "work.finished", paused: "work.state.paused", stopped: "work.state.stopped", notAccepted: "work.state.notAccepted", canceled: "work.state.canceled" };

/** One line: where it is, what it is, one grey line saying where it stands, and when. A team hangs
 *  below on a curve. */
function Line({ row, words, items = [], onOpen }: { row: Row; words: string; items?: MenuItem[]; onOpen?: () => void }) {
  const assistant = useAssistant();
  const router = useRouter();
  const time = useRunTime();
  const { session } = row;
  const open = onOpen ?? (() => (session ? assistant.openSession(session) : row.kind === "task" ? router.push(taskHref(row.task.id)) : undefined));
  const current = session !== null && assistant.open && assistant.session === session;
  const team = row.kind === "team" ? row.team : [];
  return (
    <li data-testid="work-row" data-state={row.state}>
      <ContextMenu items={items}>
        <Pressable onClick={open} aria-current={current || undefined} className={`focus-ring flex w-full items-start gap-3 rounded-lg px-3 py-2 text-left transition-colors duration-fast hover:bg-hover ${current ? "bg-selected" : ""}`}>
          <span className="flex h-5 shrink-0 items-center"><StateMark state={MARK[row.state]} /></span>
          <span className="flex min-w-0 flex-1 flex-col">
            <span className="truncate text-md text-ink-primary" title={row.title}>{row.title}</span>
            <span className={`truncate text-sm ${row.state === "asks" ? "text-agent-waiting" : "text-ink-muted"}`} title={words}>{words}</span>
            {team.length ? (
              <span data-testid="work-team" className="mt-1 flex items-center gap-2 text-sm text-ink-muted">
                <Curve />
                <span className="flex shrink-0 items-center gap-1">{team.map((one) => <AgentFace key={one.id} id={one.owner} />)}</span>
                {t("work.done", { done: team.filter((one) => workState(one) === "done").length, total: team.length })}
              </span>
            ) : null}
          </span>
          {/* What's to come says its time in its own line. */}
          {row.state === "next" ? null : <time dateTime={row.time} className="shrink-0 text-sm tabular-nums text-ink-muted">{time(row.time)}</time>}
        </Pressable>
      </ContextMenu>
      <Files sessions={[session, ...team.map((one) => one.owner_session)]} />
    </li>
  );
}

/** What it made, hanging below it: each opens. */
function Files({ sessions }: { sessions: readonly (string | null | undefined)[] }) {
  const source = useOpenSource();
  const files = (useFilesMade().data?.files ?? []).filter((file) => sessions.includes(file.session));
  if (!files.length) return null;
  return (
    <div data-testid="work-files" className="flex items-start gap-2 px-6 pb-2 text-sm text-ink-secondary">
      <Curve />
      <span className="flex min-w-0 flex-wrap gap-x-3 gap-y-1">{files.map((file) => <Pressable key={file.path} title={file.name} onClick={() => source.open(fileSource(file.path))} className="focus-ring max-w-full truncate rounded-sm text-left underline-offset-2 hover:underline">{file.name}</Pressable>)}</span>
    </div>
  );
}

/** Whose it is, unless the title says so already or that agent is gone. */
const whose = (who: string | undefined, title: string, what: string) => (who && who !== title ? t("work.line", { who, what }) : what);

function TeamLine({ row }: { row: Extract<Row, { kind: "team" }> }) {
  const cardOf = useAgentCard();
  const menu = useWorkMenu(row.task);
  // Its latest step matters only while it works.
  const step = useTeamTask(row.state === "working" ? row.task.id : null).data?.steps?.at(-1)?.tool;
  const planned = row.state === "working" ? row.task.plan?.find((one) => one.state === "in_progress")?.text : undefined;
  return <>{menu.dialog}<Line row={row} items={menu.items} words={whose(cardOf(row.task.owner)?.name, row.title, planned ?? (step ? stepNow(step) : t(LABEL[row.state])))} /></>;
}

/** What came of it, as one line: its first words that aren't a table or a heading. */
const came = (result: string | null | undefined) => plainText((result ?? "").split("\n").find((line) => /^[^|#\s]/.test(line)) ?? "").replace(/[*`_]+/g, "");

function TaskLine({ row }: { row: Extract<Row, { kind: "task" }> }) {
  const { task, state } = row;
  const next = useNext(task);
  const menu = useTaskMenu();
  const words = state === "asks" ? (!task.started ? t("work.toStart") : task.needs || (task.ready ? t("todo.ready", { count: task.ready }) : t("work.needsAnswer"))) : next || (state === "done" && came(task.result)) || t(LABEL[state]);
  return <Line row={row} items={menu(task)} words={words} />;
}

function ChatLine({ row }: { row: Extract<Row, { kind: "chat" }> }) {
  const cardOf = useAgentCard();
  return <Line row={row} words={whose(cardOf(row.agent)?.name, row.title, t(LABEL[row.state]))} />;
}

function OwnLine({ row, items }: { row: Extract<Row, { kind: "wakeup" | "routine" }>; items: MenuItem[] }) {
  const when = useWhen();
  const router = useRouter();
  if (row.kind === "routine") {
    const last = row.routine.last_run!;
    return <Line row={row} items={items} words={last.summary || t(last.result === "failed" ? "routines.state.failed" : "routine.result.needs_you")} {...(row.session ? {} : { onOpen: () => router.push(pageOf({ routine: row.routine })) })} />;
  }
  const { status, error, due, waits_text: waits } = row.wakeup;
  const words = row.state === "asks" ? error || t(status === "missed" ? "routines.state.missed" : "routines.state.failed") : row.state === "working" ? t("work.working") : due ? t("work.wakes", { when: when(due) }) : (waits ?? "");
  return <Line row={row} items={items} words={words} />;
}

/** Everything Posty and the agents have in hand, by what it needs: the person first, then what's
 *  going, what's up next and what's done. Each group folds, and stays as it was left. */
export function WorkList() {
  const { rows, isPending, isError, refetch } = useWorkRows();
  const [all, setAll] = useState(false);
  const now = useNow();
  const { items, dialogs } = useRoutineActions();
  if (isPending) return <Skeleton className="m-6 h-6" />;
  if (isError) return <div className="p-6"><ErrorState title={t("work.error")} onRetry={refetch} /></div>;
  if (!rows.length) return <EmptyState icon="agent" title={t("work.empty")} />;
  const line = (row: Row) => (row.kind === "team" ? <TeamLine key={row.key} row={row} /> : row.kind === "task" ? <TaskLine key={row.key} row={row} /> : row.kind === "chat" ? <ChatLine key={row.key} row={row} /> : <OwnLine key={row.key} row={row} items={items(row.kind === "routine" ? { routine: row.routine } : { wakeup: row.wakeup })} />);
  const of = (...states: WorkState[]) => rows.filter((row) => states.includes(row.state));
  // The soonest first; what waits for someone rather than a time comes after.
  const startOf = (row: Row) => (row.kind === "task" ? (row.task.start_at ?? row.task.nudge_at) : row.kind === "wakeup" ? row.wakeup.due : null);
  const at = (row: Row) => { const start = startOf(row); return start ? Date.parse(start) : now + Number.MAX_SAFE_INTEGER / 2; };
  const next = of("next").sort((a, b) => at(a) - at(b));
  const done = of("done", "stopped", "notAccepted", "canceled");
  const group = (id: string, title: string, list: readonly Row[], more = false) => (list.length ? (
    <Section title={title} count={list.length} counted fold={`work.${id}`} indent={false}>
      <ul className="flex flex-col">{(more && !all ? list.slice(0, DONE_SHOWN) : list).map(line)}</ul>
      {more && !all && list.length > DONE_SHOWN ? <Button variant="quiet" onClick={() => setAll(true)}>{t("work.showAll")}</Button> : null}
    </Section>
  ) : null);
  return (
    <div data-testid="work-list" className="flex flex-col gap-6">
      {dialogs}
      {group("asks", t("sessions.waitingOnYou"), of("asks"))}
      {group("working", t("work.working"), of("working", "paused"))}
      {group("next", t("work.next"), next)}
      {group("done", t("work.finished"), done, true)}
    </div>
  );
}
