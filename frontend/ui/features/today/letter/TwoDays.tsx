"use client";

import { useState, type DragEvent, type ReactNode } from "react";
import type { DayMark, Task } from "@/ui/client/contracts.generated";
import { useRunTime } from "@/ui/client/format";
import { dayOf, isLate, isOverdue, type Todo } from "@/ui/client/todos";
import type { DayItem, DayView } from "@/ui/features/agent/routines/dayView";
import { TODO_DRAG } from "@/ui/features/planner/TodoRow";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import type { TodoActions } from "@/ui/features/planner/useTodoActions";
import { RoundCheck } from "@/ui/primitives/Checkbox";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Reveal } from "@/ui/primitives/Motion";
import { Pressable } from "@/ui/primitives/Pressable";
import { TextLink } from "@/ui/primitives/TextLink";
import { t, type StringKey } from "@/ui/strings";
import { More } from "./More";
import { planOf } from "./needs";

const SHOWN = 5;
const OPENED = 10;

interface Row {
  key: string;
  at: string;
  name: string;
  tone: "next" | "ahead" | "past";
  /** A to-do's circle. Times stand at the end in both columns (2026-12-28). */
  tick?: ReactNode;
  late?: boolean;
  /** For what's finished: the result in words, before its time. */
  end?: ReactNode;
  items?: readonly MenuItem[];
  onOpen?: () => void;
  /** The to-do's key, on a line that can be carried to the other column. */
  drag?: string;
}

const STANDS: Readonly<Record<Exclude<NonNullable<DayMark["task_state"]>, "open">, StringKey>> = { planned: "work.next", working: "work.working", waiting_you: "sessions.waitingOnYou", waiting_others: "matters.state.waiting_on_others", canceled: "work.state.canceled" };
const TONES = { next: "font-medium text-time-now", ahead: "text-ink-muted", past: "text-ink-muted" } as const;

function DayRow({ row, onCarry }: { row: Row; onCarry: (key: string | null) => void }) {
  const when = <span className={`shrink-0 whitespace-nowrap text-sm tabular-nums ${row.late ? "font-medium text-status-warning" : TONES[row.tone]}`}>{row.at}</span>;
  return (
    <ContextMenu items={row.items ?? []}>
      <li
        draggable={Boolean(row.drag)}
        onDragStart={(event) => { event.dataTransfer.setData(TODO_DRAG, row.drag!); event.dataTransfer.effectAllowed = "move"; onCarry(row.drag!); }}
        onDragEnd={() => onCarry(null)}
        className="-mx-2 rounded-md transition-colors duration-fast hover:bg-hover data-[state=open]:bg-hover" data-testid="day-line" data-tone={row.tone}>
        <div className="flex items-start gap-3 px-2">
        {row.tick ? <span className="flex h-control shrink-0 items-center">{row.tick}</span> : null}
        <Pressable disabled={!row.onOpen} onClick={row.onOpen} className="flex min-h-control min-w-0 flex-1 items-center rounded-md py-1 text-left text-md">
          <span className="flex min-w-0 flex-1 items-baseline gap-3">
          <span className={`min-w-0 flex-1 break-words ${row.tone === "past" ? "text-ink-muted" : "text-ink-primary"}`}>{row.name}</span>
          {row.end ? <span className="shrink-0 text-sm text-ink-muted">{row.end}</span> : null}
          {when}
          </span>
        </Pressable>
        </div>
      </li>
    </ContextMenu>
  );
}

function Column({ title, rows, open, onToggle, place, href, onCarry, onDrop }: { title: string; rows: readonly Row[]; open: boolean; onToggle: () => void; place: string; href: string; onCarry: (key: string | null) => void; /** Set while a line from the other column is carried. */ onDrop: (() => void) | undefined }) {
  const { first, rest, beyond } = planOf(rows, SHOWN, OPENED);
  const [over, setOver] = useState(false);
  const accepts = (event: DragEvent) => Boolean(onDrop) && event.dataTransfer.types.includes(TODO_DRAG);
  // Each column draws its own line, so the two stop short of the one between them.
  return (
    <section
      aria-label={title}
      data-over={(over && Boolean(onDrop)) || undefined}
      onDragOver={(event) => { if (accepts(event)) { event.preventDefault(); setOver(true); } }}
      onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false); }}
      onDrop={(event) => { if (accepts(event)) { event.preventDefault(); setOver(false); onDrop?.(); } }}
      className="relative flex min-w-0 flex-1 flex-col border-t border-line-subtle pt-6"
    >
      {over && onDrop ? <span aria-hidden className="pointer-events-none absolute -inset-x-3 inset-y-0 rounded-md bg-hover" /> : null}
      <h2 className="pb-3 text-lg font-medium text-ink-primary">{title}</h2>
      {rows.length ? <ul>{first.map((row) => <DayRow key={row.key} row={row} onCarry={onCarry} />)}</ul> : <p className="flex h-control items-center text-md text-ink-muted">{t("today.day.none")}</p>}
      <div className="-mx-2">
        <Reveal open={open}>
          <div className="px-2">
            <ul>{rest.map((row) => <DayRow key={row.key} row={row} onCarry={onCarry} />)}</ul>
            {beyond.length ? <TextLink href={href} className="inline-flex h-control items-center text-md">{t("today.more.elsewhere", { count: beyond.length, place })}</TextLink> : null}
          </div>
        </Reveal>
      </div>
      {rest.length ? <More open={open} count={rest.length + beyond.length} onToggle={onToggle} /> : null}
    </section>
  );
}

/** The person's day beside the agent's: everything set for today, late first, then what's done, in grey. One "more"
 *  opens both, so the two stay level. */
export function TwoDays({ agent, now, due, finished, next, todos, onOpenTodo, view, nextRoutine, routineItems, onOpenRoutine }: { agent: string; now: string; due: readonly Todo[]; finished: readonly Todo[]; next: Todo | undefined; todos: TodoActions; onOpenTodo: (todo: Todo) => void; view: DayView; nextRoutine: DayItem | undefined; routineItems: (item: DayItem) => MenuItem[]; onOpenRoutine: (item: DayItem) => void }) {
  const [open, setOpen] = useState(false);
  const assistant = useAssistant();
  const time = useRunTime();
  const toggle = () => setOpen(!open);
  const [carried, setCarried] = useState<string | null>(null);
  const today = now.slice(0, 10);
  const circle = (todo: Todo) => <RoundCheck label={t("today.needs.tick", { title: todo.title })} checked={Boolean(todo.completed)} onChange={(on) => todos.done(todo, on)} />;
  // A to-do Posty was handed stands in Posty's day, so it's in one place.
  const handed = (todo: Todo) => todo.kind === "task" && (todo.row as Task).done_by === "posty";
  const mine: Row[] = [
    ...due.filter((todo) => !handed(todo)).map((todo): Row => { const late = isLate(todo, now); return { key: todo.key, drag: todo.key, tick: circle(todo), late, at: isOverdue(todo, today) ? t("todo.section.overdue") : todo.time ? time(`${todo.day}T${todo.time}`) : "", name: todo.title, tone: todo === next ? "next" : "ahead", items: todos.items(todo), onOpen: () => onOpenTodo(todo) }; }),
    ...finished.filter((todo) => dayOf(todo.completed as string) === today).reverse().map((todo): Row => ({ key: todo.key, tick: circle(todo), at: time(todo.completed as string), name: todo.title, tone: "past", items: todos.items(todo), onOpen: () => onOpenTodo(todo) })),
  ];
  // A run that ended hasn't finished its task, so a task says where it is.
  const result = (mark: DayMark) => (mark.task_state ? (mark.task_state === "open" ? null : <span className={mark.task_state === "waiting_you" ? "text-agent-waiting" : undefined}>{t(STANDS[mark.task_state])}</span>) : mark.result === "nothing_new" ? t("routine.result.nothing_new") : t("today.day.done"));
  // What waits for them comes first, so a long day never folds it away.
  const asks = (mark: DayMark) => mark.task_state === "waiting_you";
  const carries = (task: number | null | undefined) => {
    const todo = due.find((one) => handed(one) && one.id === task);
    return todo ? { drag: todo.key, items: todos.items(todo) } : {};
  };
  const ran = (mark: DayMark): Row => { const { session } = mark; return { key: `${mark.run ?? mark.wakeup}-${mark.time}`, at: time(mark.time), name: mark.name, tone: asks(mark) ? "ahead" : "past", end: result(mark), ...carries(mark.task), ...(session ? { onOpen: () => assistant.openSession(session) } : {}) }; };
  // One with a run today already has its line.
  const ran_today = new Set([...view.done.map((mark) => mark.task), ...view.today.map((item) => ("wakeup" in item.of ? item.of.wakeup?.task : null))]);
  const theirs: Row[] = [
    ...due.filter((todo) => handed(todo) && !ran_today.has(todo.id)).map((todo): Row => ({ key: todo.key, drag: todo.key, at: todo.time ? time(`${todo.day}T${todo.time}`) : "", name: todo.title, tone: "ahead", items: todos.items(todo), onOpen: () => onOpenTodo(todo) })),
    ...view.done.filter(asks).map(ran),
    ...view.today.map((item): Row => ({ key: item.key, at: item.state === "upcoming" && item.at ? time(item.at) : t("today.day.running"), name: item.name, tone: item === nextRoutine ? "next" : "ahead", items: routineItems(item), ...carries("wakeup" in item.of ? item.of.wakeup?.task : null), onOpen: () => onOpenRoutine(item) })),
    ...view.done.filter((mark) => !asks(mark)).map(ran),
  ];
  // The same two actions as the right-click menu, so there's one way to hand over.
  const dropped = (from: readonly Row[], act: (todo: Todo) => void) => {
    const todo = from.some((row) => row.drag === carried) ? due.find((one) => one.key === carried) : undefined;
    return todo ? () => { setCarried(null); act(todo); } : undefined;
  };
  return (
    <div data-testid="two-days" className="flex gap-6 max-sm:flex-col">
      <Column title={t("today.day.mine")} rows={mine} open={open} onToggle={toggle} place={t("nav.todo")} href="/planner" onCarry={setCarried} onDrop={dropped(theirs, todos.mine)} />
      <div aria-hidden data-testid="day-divider" className="mt-4 w-px shrink-0 bg-line-subtle max-sm:hidden" />
      <Column title={t("today.day.agent", { agent })} rows={theirs} open={open} onToggle={toggle} place={t("nav.schedules")} href="/agent/schedules" onCarry={setCarried} onDrop={dropped(mine, todos.doIt)} />
    </div>
  );
}
