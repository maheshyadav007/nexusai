"use client";

import { useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import type { DayMark } from "@/ui/client/contracts.generated";
import { useRunTime } from "@/ui/client/format";
import { dayOf, type Todo } from "@/ui/client/todos";
import type { DayItem, DayView } from "@/ui/features/agent/routines/dayView";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import type { TodoActions } from "@/ui/features/planner/useTodoActions";
import { Icon } from "@/ui/icons";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Reveal } from "@/ui/primitives/Motion";
import { Pressable } from "@/ui/primitives/Pressable";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";
import { More } from "./More";
import { planOf } from "./needs";

const SHOWN = 3;
const OPENED = 10;

interface Row {
  key: string;
  at: string;
  name: string;
  tone: "next" | "ahead" | "past";
  /** For what's finished: a tick, or the result in words. */
  end?: ReactNode;
  items?: readonly MenuItem[];
  onOpen?: () => void;
}

const TONES = { next: "font-medium text-time-now", ahead: "text-ink-muted", past: "text-ink-muted" } as const;

function DayRow({ row }: { row: Row }) {
  return (
    <ContextMenu items={row.items ?? []}>
      <li className="-mx-2 rounded-md transition-colors duration-fast hover:bg-hover data-[state=open]:bg-hover" data-testid="day-line" data-tone={row.tone}>
        <Pressable disabled={!row.onOpen} onClick={row.onOpen} className="flex min-h-control w-full items-baseline gap-3 rounded-md px-2 py-1 text-left text-lg">
          <span className={`w-guide shrink-0 whitespace-nowrap text-md tabular-nums ${TONES[row.tone]}`}>{row.at}</span>
          <span className={`min-w-0 flex-1 break-words ${row.tone === "past" ? "text-ink-muted" : "text-ink-primary"}`}>{row.name}</span>
          {row.end ? <span className="shrink-0 text-sm text-ink-muted">{row.end}</span> : null}
        </Pressable>
      </li>
    </ContextMenu>
  );
}

function Column({ title, rows, open, onToggle, place, href }: { title: string; rows: readonly Row[]; open: boolean; onToggle: () => void; place: string; href: string }) {
  const { first, rest, beyond } = planOf(rows, SHOWN, OPENED);
  return (
    <section aria-label={title} className="flex min-w-0 flex-1 flex-col">
      <h2 className="pb-2 font-serif text-xl text-ink-primary">{title}</h2>
      {rows.length ? <ul>{first.map((row) => <DayRow key={row.key} row={row} />)}</ul> : <p className="flex h-control items-center text-lg text-ink-muted">{t("today.day.none")}</p>}
      <div className="-mx-2">
        <Reveal open={open}>
          <div className="px-2">
            <ul>{rest.map((row) => <DayRow key={row.key} row={row} />)}</ul>
            {beyond.length ? <TextLink href={href} className="inline-flex h-control items-center text-md">{t("today.more.elsewhere", { count: beyond.length, place })}</TextLink> : null}
          </div>
        </Reveal>
      </div>
      {rest.length ? <More open={open} count={rest.length + beyond.length} onToggle={onToggle} /> : null}
    </section>
  );
}

const DONE = <Icon name="check" className="h-3 w-3" />;

/** The person's day beside the agent's: what's still to come, then what's done, in grey. One "more"
 *  opens both, so the two stay level. */
export function TwoDays({ agent, today, coming, finished, next, todos, view, nextRoutine, routineItems, onOpenRoutine }: { agent: string; today: string; coming: readonly Todo[]; finished: readonly Todo[]; next: Todo | undefined; todos: TodoActions; view: DayView; nextRoutine: DayItem | undefined; routineItems: (item: DayItem) => MenuItem[]; onOpenRoutine: (item: DayItem) => void }) {
  const [open, setOpen] = useState(false);
  const router = useRouter();
  const assistant = useAssistant();
  const time = useRunTime();
  const toggle = () => setOpen(!open);
  const toPlanner = () => router.push("/planner");
  const mine: Row[] = [
    ...coming.map((todo): Row => ({ key: todo.key, at: time(`${todo.day}T${todo.time}`), name: todo.title, tone: todo === next ? "next" : "ahead", items: todos.items(todo), onOpen: toPlanner })),
    ...finished.filter((todo) => dayOf(todo.completed as string) === today).reverse().map((todo): Row => ({ key: todo.key, at: time(todo.completed as string), name: todo.title, tone: "past", end: <><span className="sr-only">{t("today.day.done")}</span>{DONE}</>, items: todos.items(todo), onOpen: toPlanner })),
  ];
  const result = (mark: DayMark) => (mark.result === "nothing_new" ? t("routine.result.nothing_new") : t("today.day.done"));
  const theirs: Row[] = [
    ...view.today.map((item): Row => ({ key: item.key, at: item.state === "upcoming" && item.at ? time(item.at) : t("today.day.running"), name: item.name, tone: item === nextRoutine ? "next" : "ahead", items: routineItems(item), onOpen: () => onOpenRoutine(item) })),
    ...view.done.map((mark): Row => { const { session } = mark; return { key: `${mark.run ?? mark.wakeup}-${mark.time}`, at: time(mark.time), name: mark.name, tone: "past", end: result(mark), ...(session ? { onOpen: () => assistant.openSession(session) } : {}) }; }),
  ];
  return (
    <div data-testid="two-days" className="flex gap-6 border-t border-line-subtle pt-6 max-sm:flex-col">
      <Column title={t("today.day.mine")} rows={mine} open={open} onToggle={toggle} place={t("nav.todo")} href="/planner" />
      <Column title={t("today.day.agent", { agent })} rows={theirs} open={open} onToggle={toggle} place={t("nav.schedules")} href="/agent/schedules" />
    </div>
  );
}
