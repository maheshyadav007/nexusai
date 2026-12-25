"use client";

import { useEffect, useMemo, useState, type DragEvent } from "react";
import appConfig from "@/app.config.json";
import { useNow } from "@/ui/client/clock";
import { useDateOnly } from "@/ui/client/format";
import { groupsOf, localNow, NO_DATE, pinOf, todosOf, todoView, twoWeeks, type Todo, type When } from "@/ui/client/todos";
import type { Task } from "@/ui/client/contracts.generated";
import { useReminders, useTasks, useTodoPins } from "@/ui/client/work";
import { Fold, Folded, Section } from "@/ui/features/agent/routines/DaySections";
import { Icon } from "@/ui/icons";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { DaysRuler } from "@/ui/primitives/DaysRuler";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Page } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Pressable } from "@/ui/primitives/Pressable";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn } from "@/ui/strings";
import { AddTodo } from "./AddTodo";
import { TODO_DRAG, TodoRow, type Under } from "./TodoRow";
import { useTodoActions } from "./useTodoActions";
import type { Who } from "./WhoPicker";
import { useDayWord } from "./words";

type View = "day" | "pinned";
const FIRST = 8;
const NO_TODOS: Todo[] = [];

/** The view used last, kept in this browser. */
function useView(): [View, (view: View) => void] {
  const [view, setView] = useState<View>("day");
  useEffect(() => {
    try {
      if (localStorage.getItem(appConfig.storageKeys.todoView) === "pinned") setView("pinned");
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

function Weeks({ todos, now, next, adding, onOpen, onDrop }: { todos: readonly Todo[]; now: string; next: Todo | undefined; adding: When; onOpen: (todo: Todo) => void; onDrop: (key: string, day: string) => void }) {
  const today = now.slice(0, 10);
  const dayWord = useDayWord(today);
  const dateOnly = useDateOnly();
  const weekday = new Intl.DateTimeFormat(undefined, { weekday: "short" });
  const days = twoWeeks(todos, now, next).map(({ day, todos: on }, index) => {
    const date = new Date(`${day}T12:00`);
    const marks = on.map(({ todo, tone }) => ({ id: todo.key, tone, label: todo.title, onOpen: () => onOpen(todo) }));
    return {
      id: day,
      name: day === today ? t("todo.day.today") : weekday.format(date),
      date: `${weekday.format(date)} ${dateOnly(day)}`,
      label: tn("todo.weeks.day", on.length, { day: dayWord(day, true) }),
      marks: adding.due === day ? [{ id: "new", tone: "new" as const, label: t("todo.weeks.new") }, ...marks] : marks,
      today: day === today,
      weekend: date.getDay() % 6 === 0,
      first: index % 7 === 0,
    };
  });
  const carried = (event: DragEvent) => event.dataTransfer.types.includes(TODO_DRAG);
  return <DaysRuler label={t("todo.weeks")} days={days} carried={carried} onDrop={(event, day) => onDrop(event.dataTransfer.getData(TODO_DRAG), day)} />;
}

/** Tasks and reminders as one list: by day, or only the rooms and people pinned (2026-12-24). */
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
  const [open, setOpen] = useState<string | null>(null);
  const [showDone, setShowDone] = useState(false);
  const [adding, setAdding] = useState(NO_DATE);

  const pins = useMemo(() => pinned.data?.pins ?? [], [pinned.data]);
  const ready = Boolean(tasks.data && reminders.data);
  const todos = useMemo(() => (tasks.data && reminders.data ? todosOf(tasks.data.tasks, reminders.data.reminders, today) : NO_TODOS), [tasks.data, reminders.data, today]);
  const view = useMemo(() => todoView(todos, now), [todos, now]);
  const groups = useMemo(() => groupsOf(todos, pins), [todos, pins]);
  // With nothing pinned there's one list and no switch.
  const shown: View = pins.length ? chosen : "day";
  const actions = useTodoActions({ now, pins, onOpen: (todo) => setOpen(todo.key) });

  const row = (under: Under) => (todo: Todo) => <TodoRow key={todo.key} todo={todo} under={under} moment={moment} now={now} next={todo === view.next} open={open === todo.key} onOpen={setOpen} actions={actions} />;
  const added = ({ when, who }: { when: When; who: Who }) => {
    // On Pinned it may have gone where it can't be seen.
    const seen = pinOf({ row: { room: who.room?.id ?? null, asked_by: who.person } as Task } as Todo, pins);
    if (shown === "pinned" && !seen) toast({ title: when.due ? t("todo.said.added", { day: dayWord(when.due, true) }) : t("todo.said.addedUndated") });
  };
  const onRuler = shown === "pinned" ? todos.filter((todo) => pinOf(todo, pins)) : todos;
  const openMark = (todo: Todo) => {
    if (todo.completed) { setView("day"); setShowDone(true); }
    setOpen(todo.key);
    requestAnimationFrame(() => document.querySelector("[data-testid=todo][data-state=open]")?.scrollIntoView({ block: "nearest" }));
  };
  const failed = [tasks, reminders].filter((one) => one.isError);
  const quiet = groups.filter((group) => !group.todos.length).map((group) => group.pin);
  const doneWord = view.doneToday ? t("todo.done", { count: view.doneToday }) : t("todo.doneBefore");
  return (
    <Page label={t("nav.todo")}>
      <PageHeader title={t("nav.todo")} action={pins.length ? <Segmented hideLabel label={t("todo.view")} value={shown} options={[{ value: "day", label: t("todo.view.day") }, { value: "pinned", label: t("todo.view.pinned") }]} onChange={setView} /> : undefined} />
      <div className="mx-auto flex w-full max-w-reading flex-col gap-5">
        <AddTodo now={now} onWhen={setAdding} onAdded={added} />
        {failed.length ? <ErrorState title={t("todo.error")} onRetry={() => failed.forEach((one) => void one.refetch())} /> : null}
        {!ready && !failed.length ? <><Skeleton className="h-ruler w-full" /><Skeleton className="h-6 w-full" /><Skeleton className="h-6 w-full" /></> : null}
        {ready ? <Weeks todos={onRuler} now={now} next={view.next} adding={adding} onOpen={openMark} onDrop={(key, day) => { const todo = todos.find((one) => one.key === key); if (todo) actions.move(todo, day); }} /> : null}
        {ready && shown === "day" ? (
          <>
            {todos.length ? (
              <Section title={t("todo.section.today")} end={view.done.length ? <Fold open={showDone} onToggle={() => setShowDone(!showDone)}>{doneWord}</Fold> : null}>
                {showDone ? <div data-testid="todo-done"><Folded rows={view.done} first={Math.max(view.doneToday, FIRST)}>{row("done")}</Folded></div> : null}
                {view.today.length ? <Folded rows={view.today} first={FIRST * 2}>{row("day")}</Folded> : <p className="px-3 py-2 text-md text-ink-muted">{t(view.doneToday ? "todo.today.finished" : "todo.today.none")}</p>}
              </Section>
            ) : <EmptyState done icon="tasks" title={t("todo.empty")} />}
            {view.suggested.length ? <Section title={t("todo.section.suggested")}><Folded rows={view.suggested} first={FIRST}>{row("day")}</Folded></Section> : null}
            {view.later.length ? <Section title={t("todo.section.later")}><Folded rows={view.later} first={FIRST}>{row("day")}</Folded></Section> : null}
            {view.undated.length ? <Section title={t("todo.section.undated")}><Folded rows={view.undated} first={FIRST}>{row("day")}</Folded></Section> : null}
          </>
        ) : null}
        {ready && shown === "pinned" ? (
          <>
            {groups.filter((group) => group.todos.length).map(({ pin, todos: rows }) => (
              <Section key={pin.id} title={pin.name} heading={(heading) => <ContextMenu items={[actions.pinItem(pin.room ? { room: pin.room, name: pin.name } : { person: pin.name, name: pin.name })]}><span tabIndex={0} className="focus-ring -ml-2 flex items-center gap-2 rounded-md px-2 transition-colors duration-fast hover:bg-hover"><Icon name={pin.room ? "roomGroup" : "person"} className="h-4 w-4 text-ink-muted" />{heading}</span></ContextMenu>}>
                <ul className="flex flex-col">{rows.map(row(pin.room ? "room" : "person"))}</ul>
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
    </Page>
  );
}
