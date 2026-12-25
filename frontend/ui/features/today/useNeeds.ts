import { useMemo } from "react";
import { isoDay, useNow } from "@/ui/client/clock";
import { localNow, todosOf, todoView } from "@/ui/client/todos";
import { useMatterList, useReminders, useTasks, useToday } from "@/ui/client/work";
import { useDay } from "@/ui/features/agent/routines/useDay";
import { useSetup } from "./FinishSetup";
import { countOf, needsOf } from "./letter/needs";

const NO_ROWS: never[] = [];

/** What needs the person today, and how many: the letter and the sidebar's Today row both read it
 *  here, so they never say different numbers. */
export function useNeeds() {
  const moment = useNow();
  const now = localNow(moment);
  const dayNow = isoDay(new Date(moment));
  const today = useToday();
  const list = useMatterList(false);
  const tasks = useTasks(true);
  const reminders = useReminders(true);
  const day = useDay(moment);
  const setup = useSetup();
  const all = useMemo(() => todosOf(tasks.data?.tasks ?? [], reminders.data?.reminders ?? [], dayNow), [tasks.data, reminders.data, dayNow]);
  const todos = useMemo(() => todoView(all, now), [all, now]);
  const sections = today.data?.prep_session ? today.data.prep_sections : null;
  const matters = list.data?.matters ?? NO_ROWS;
  const needs = needsOf({ setup: setup.lines, sections, matters, stopped: day.view.needs, todos: todos.today, now });
  return { now, dayNow, today, day, setup, all, todos, sections, needs, count: countOf(needs, matters), ready: Boolean(today.data && list.data && tasks.data && reminders.data) };
}
