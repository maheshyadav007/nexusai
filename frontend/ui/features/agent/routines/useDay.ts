import { useMemo } from "react";
import type { DayMark } from "@/ui/client/contracts.generated";
import { isoDay } from "@/ui/client/clock";
import { useAllWakeUps } from "@/ui/client/sessions";
import { useChecks, useRoutineDay, useRoutines, useSchedules } from "@/ui/client/work";
import { dayView, nextOf, preps } from "./dayView";

/** Everything that runs by itself, as one day: the same for the Routines page and Today. */
export function useDay(now: number) {
  const schedules = useSchedules();
  const routines = useRoutines();
  const checks = useChecks();
  const wakeups = useAllWakeUps();
  const day = useRoutineDay(isoDay(new Date(now)));
  const rows = useMemo(() => schedules.data?.schedules ?? [], [schedules.data]);
  const kept = useMemo(() => routines.data?.routines ?? [], [routines.data]);
  const waiting = useMemo(() => wakeups.data?.wakeups ?? [], [wakeups.data]);
  // The daily prep is the Brief writer's, so the day doesn't know it; its next run goes on the ruler here.
  const marks = useMemo(() => {
    const today = new Date(now).toDateString();
    const prep = preps(rows).filter((row) => row.enabled !== false && row.next_run && new Date(row.next_run).toDateString() === today).map((row): DayMark => ({ time: row.next_run as string, state: "upcoming", name: row.title }));
    return [...(day.data?.marks ?? []), ...prep];
  }, [day.data, rows, now]);
  const view = useMemo(() => dayView({ routines: kept, wakeups: waiting, schedules: rows, checks: checks.data?.checks ?? [], marks, now }), [kept, waiting, rows, checks.data, marks, now]);
  const next = nextOf(view);
  return { view, marks, next, nextToday: next && view.today.includes(next) ? next : undefined, rows, kept, waiting, schedules, asked: [schedules, routines, wakeups, day] };
}
