"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState, type DragEvent } from "react";
import appConfig from "@/app.config.json";
import { useNow } from "@/ui/client/clock";
import { useDateOnly } from "@/ui/client/format";
import { groupsOf, isOverdue, localNow, NO_DATE, pinOf, suggestionsOf, todosOf, todoView, twoWeeks, withDone, type Suggestion, type Todo, type When } from "@/ui/client/todos";
import type { Task } from "@/ui/client/contracts.generated";
import { useReminders, useTasks, useTodoPins } from "@/ui/client/work";
import { Icon } from "@/ui/icons";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { DaysRuler } from "@/ui/primitives/DaysRuler";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Menu } from "@/ui/primitives/Menu";
import { Page, PageHeader } from "@/ui/primitives/Page";
import { Pressable } from "@/ui/primitives/Pressable";
import { Folded, Section, useRemembered } from "@/ui/primitives/Section";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn } from "@/ui/strings";
import { AddTodo } from "./AddTodo";
import type { Under } from "./source";
import { useTodoDialog } from "./TodoDialog";
import { TODO_DRAG, TodoRow } from "./TodoRow";
import type { Who } from "./WhoPicker";
import { useDayWord } from "./words";

type View = "day" | "pinned" | "suggested";
const VIEWS: readonly string[] = ["day", "pinned", "suggested"] satisfies View[];
const FIRST = 8;
const NO_TODOS: Todo[] = [];

/** The view used last, kept in this browser. */
function useView(): [View, (view: View) => void] {
  const [view, setView] = useState<View>("day");
  useEffect(() => {
    try {
      const kept = localStorage.getItem(appConfig.storageKeys.todoView);
      if (kept && VIEWS.includes(kept)) setView(kept as View);
    } catch {
      // A blocked store only means it opens on Day.
    }
  }, []);
  return [view, (next) => {
    setView(next);
    try {
      localStorage.setItem(appConfig.storageKeys.todoView, next);
    } catch {
      // As above.
    }
  }];
}

function Weeks({ todos, now, next, proposed, adding, onOpen, onDrop }: { todos: readonly Todo[]; now: string; next: Todo | undefined; proposed: boolean; adding: When; onOpen: (todo: Todo) => void; onDrop: (key: string, day: string) => void }) {
  const today = now.slice(0, 10);
  const dayWord = useDayWord(today);
  const dateOnly = useDateOnly();
  const weekday = new Intl.DateTimeFormat(undefined, { weekday: "short" });
  const days = twoWeeks(todos, now, next, proposed).map(({ day, todos: on }) => {
    const date = new Date(`${day}T12:00`);
    const marks = on.map(({ todo, tone }) => ({ id: todo.key, tone, label: todo.title, onOpen: () => onOpen(todo) }));
    return {
      id: day,
      name: day === today ? t("todo.day.today") : weekday.format(date),
      date: `${weekday.format(date)} ${dateOnly(day)}`,
      label: tn("todo.weeks.day", on.length, { day: dayWord(day, true) }),
      marks: adding.due === day ? [{ id: "new", tone: "new" as const, label: t("todo.weeks.new") }, ...marks] : marks,
      today: day === today,
      past: day < today,
    };
  });
  const carried = (event: DragEvent) => event.dataTransfer.types.includes(TODO_DRAG);
  return <DaysRuler label={t("todo.weeks")} days={days} carried={carried} onDrop={(event, day) => onDrop(event.dataTransfer.getData(TODO_DRAG), day)} />;
}

/** Tasks and reminders as one list: by day, only the rooms and people pinned (2026-12-24), or what's
 *  suggested, which has its own page so it never buries the person's own (2026-12-25). */
export function TodoScreen() {
  const moment = useNow();
  const now = localNow(moment);
  const today = now.slice(0, 10);
  const tasks = useTasks(true);
  const reminders = useReminders(true);
  const pinned = useTodoPins();
  const toast = useToast();
  const dayWord = useDayWord(today);
  const [chosen, setView] = useView();
  const [completed, setCompleted] = useRemembered("todo.completed", false);
  const [week, setWeek] = useRemembered("todo.week", true);
  const [adding, setAdding] = useState(NO_DATE);

  const pins = useMemo(() => pinned.data?.pins ?? [], [pinned.data]);
  const ready = Boolean(tasks.data && reminders.data);
  const todos = useMemo(() => (tasks.data && reminders.data ? todosOf(tasks.data.tasks, reminders.data.reminders, today) : NO_TODOS), [tasks.data, reminders.data, today]);
  const view = useMemo(() => todoView(todos, now), [todos, now]);
  const groups = useMemo(() => groupsOf(todos, pins, completed), [todos, pins, completed]);
  const suggested = useMemo(() => suggestionsOf(view.suggested, today), [view.suggested, today]);
  const shown: View = chosen === "pinned" && !pins.length ? "day" : chosen;
  const { actions, dialog, open } = useTodoDialog({ todos, now, pins });
  // A link to one task opens it, once: closing it doesn't bring it back.
  const router = useRouter();
  const linked = useSearchParams().get("task");
  useEffect(() => {
    if (!linked || !ready) return;
    const todo = todos.find((one) => one.key === `task-${linked}`);
    if (todo) open(todo);
    router.replace("/planner");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [linked, ready]);

  const row = (under: Under) => (todo: Todo) => <TodoRow key={todo.key} todo={todo} under={under} moment={moment} now={now} next={todo === view.next} onOpen={open} actions={actions} />;
  const offer = ({ todo, twins }: Suggestion) => <TodoRow key={todo.key} todo={todo} twins={twins} under="day" moment={moment} now={now} onOpen={open} actions={actions} />;
  const added = ({ when, who }: { when: When; who: Who }) => {
    // On another view it may have gone where it can't be seen.
    const seen = shown === "day" || (shown === "pinned" && pinOf({ row: { room: who.room?.id ?? null, asked_by: who.person } as Task } as Todo, pins));
    if (!seen) toast({ title: when.due ? t("todo.said.added", { day: dayWord(when.due, true) }) : t("todo.said.addedUndated") });
  };
  const inWeek = (shown === "pinned" ? todos.filter((todo) => pinOf(todo, pins)) : todos).filter((todo) => completed || !todo.completed);
  const failed = [tasks, reminders].filter((one) => one.isError);
  const quiet = groups.filter((group) => !group.todos.length).map((group) => group.pin);
  const overdue = view.today.filter((todo) => isOverdue(todo, today));
  const dueToday = view.today.filter((todo) => !isOverdue(todo, today));
  const todayRows = completed ? withDone(view, now).filter((todo) => !isOverdue(todo, today)) : dueToday;
  const earlier = completed ? view.done.slice(view.doneToday) : NO_TODOS;
  const group = (id: string, title: string, rows: readonly Todo[], folded = false) => (rows.length ? <Section title={title} count={rows.length} fold={`todo.${id}`} folded={folded}><Folded rows={rows} first={FIRST}>{row("day")}</Folded></Section> : null);
  const offers = (id: string, title: string, rows: readonly Suggestion[], folded = false) => (rows.length ? <Section title={title} count={rows.length} fold={`todo.suggested.${id}`} folded={folded}><Folded rows={rows} first={FIRST * 2}>{offer}</Folded></Section> : null);
  return (
    <Page label={t("nav.todo")}>
      <PageHeader
        title={t("nav.todo")}
        views={
          <Segmented
            hideLabel
            label={t("todo.view")}
            value={shown}
            options={[{ value: "day", label: t("todo.view.day") }, ...(pins.length ? [{ value: "pinned" as const, label: t("todo.view.pinned") }] : []), { value: "suggested", label: suggested.count ? t("todo.view.suggested.count", { count: suggested.count }) : t("todo.view.suggested") }]}
            onChange={setView}
          />
        }
        action={
          <Menu
            label={t("todo.options")}
            trigger={<IconButton icon="settings" label={t("todo.options")} />}
            items={[{ id: "done", label: t("todo.options.done"), checked: completed, onSelect: () => setCompleted(!completed) }, { id: "week", label: t("todo.options.week"), checked: week, onSelect: () => setWeek(!week) }]}
          />
        }
      />
      <div className="mx-auto flex w-full max-w-reading flex-col gap-6">
        <AddTodo now={now} onWhen={setAdding} onAdded={added} />
        {failed.length ? <ErrorState title={t("todo.error")} onRetry={() => failed.forEach((one) => void one.refetch())} /> : null}
        {!ready && !failed.length ? <><Skeleton className="h-6 w-full" /><Skeleton className="h-6 w-full" /><Skeleton className="h-6 w-full" /></> : null}
        {ready && week ? <Weeks todos={inWeek} now={now} next={view.next} proposed={shown === "suggested"} adding={adding} onOpen={open} onDrop={(key, day) => { const todo = todos.find((one) => one.key === key); if (todo) actions.move(todo, day); }} /> : null}
        {ready && shown === "day" ? (
          view.today.length || view.later.length || view.undated.length || view.doneToday || earlier.length ? (
            <>
              {group("overdue", t("todo.section.overdue"), overdue)}
              <Section title={t("todo.section.today")} count={dueToday.length} fold="todo.today">
                {todayRows.length ? <Folded rows={todayRows} first={FIRST * 2}>{row("day")}</Folded> : null}
                {dueToday.length ? null : <p className="px-3 py-2 text-md text-ink-muted">{t(view.doneToday ? "todo.today.finished" : "todo.today.none")}</p>}
              </Section>
              {group("later", t("todo.section.later"), view.later)}
              {group("undated", t("todo.section.undated"), view.undated)}
              {group("earlier", t("todo.section.earlier"), earlier)}
            </>
          ) : <EmptyState done icon="tasks" title={t("todo.empty")} />
        ) : null}
        {ready && shown === "suggested" ? (
          view.suggested.length ? (
            <>
              {offers("today", t("todo.section.today"), suggested.today)}
              {offers("later", t("todo.section.later"), suggested.later)}
              {offers("undated", t("todo.section.undated"), suggested.undated)}
              {offers("past", t("todo.section.past"), suggested.past, true)}
            </>
          ) : <EmptyState done icon="tasks" title={t("todo.suggested.none")} />
        ) : null}
        {ready && shown === "pinned" ? (
          <>
            {groups.filter((one) => one.todos.length).map(({ pin, todos: rows }) => (
              <Section key={pin.id} title={pin.name} count={rows.filter((todo) => !todo.completed).length} fold={`todo.pin.${pin.id}`} heading={(heading) => <ContextMenu items={[actions.pinItem(pin.room ? { room: pin.room, name: pin.name } : { person: pin.name, name: pin.name })]}><span className="flex items-center gap-2"><Icon name={pin.room ? "roomGroup" : "person"} className="h-4 w-4 text-ink-muted" />{heading}</span></ContextMenu>}>
                <Folded rows={rows} first={FIRST * 2}>{row(pin.room ? "room" : "person")}</Folded>
              </Section>
            ))}
            {quiet.length ? (
              <p data-testid="pinned-quiet" className="flex flex-wrap items-center gap-x-3 px-3 text-md text-ink-muted">
                <span>{t("todo.pinned.quiet")}</span>
                {quiet.map((pin) => <ContextMenu key={pin.id} items={[actions.pinItem(pin.room ? { room: pin.room, name: pin.name } : { person: pin.name, name: pin.name })]}><Pressable className="rounded-sm transition-colors duration-fast hover:text-ink-primary">{pin.name}</Pressable></ContextMenu>)}
              </p>
            ) : null}
          </>
        ) : null}
      </div>
      {dialog}
    </Page>
  );
}
