import type { DayMark, RoutineCheck, RoutineRow, ScheduleRow, WakeUp } from "@/ui/client/contracts.generated";

/** One line on the Routines page: a routine, a wake-up in a chat, or the daily prep. */
export interface DayItem {
  key: string;
  of: { routine: RoutineRow } | { wakeup: WakeUp } | { prep: ScheduleRow };
  name: string;
  /** When it ran or runs, in UTC. None for one that waits for something. */
  at: string | null;
  state: "failed" | "missed" | "asks" | "down" | "running" | "queued" | "upcoming" | "waiting";
  /** Why it needs the person. */
  reason: string;
  /** The chat to open while it runs. */
  session: string | null;
  /** What it waits for, in words. */
  waits: string;
  icon: "fromEmail" | "chat" | "globe" | null;
}

export interface DayView {
  needs: DayItem[];
  today: DayItem[];
  later: DayItem[];
  waiting: DayItem[];
  done: DayMark[];
  paused: number;
}

export const MINUTES = 24 * 60;
/** Where a moment falls in its day by the wall clock, 0 to 1. */
export const partOfDay = (time: string | number) => {
  const date = new Date(time);
  return (date.getHours() * 60 + date.getMinutes()) / MINUTES;
};

const byTime = (a: DayItem, b: DayItem) => Date.parse(a.at ?? "") - Date.parse(b.at ?? "");
const plain = { at: null, reason: "", session: null, waits: "", icon: null } as const;
export const preps = (schedules: readonly ScheduleRow[]) => schedules.filter((row) => row.kind === "daily-prep");

/** The page's four sections. A routine that failed this morning and runs again tomorrow is in both
 *  Needs you and Later: one is about its last run, the other about its next. */
export function dayView({ routines, wakeups, schedules, checks, marks, now }: { routines: readonly RoutineRow[]; wakeups: readonly WakeUp[]; schedules: readonly ScheduleRow[]; checks: readonly RoutineCheck[]; marks: readonly DayMark[]; now: number }): DayView {
  const today = new Date(now).toDateString();
  const view: DayView = { needs: [], today: [], later: [], waiting: [], done: marks.filter((mark) => mark.state === "done"), paused: 0 };
  const plan = (item: DayItem) => (new Date(item.at as string).toDateString() === today || Date.parse(item.at as string) < now ? view.today : view.later).push(item);

  for (const routine of routines) {
    const row = { ...plain, of: { routine }, name: routine.name };
    const last = routine.last_run;
    const check = routine.kind === "check" ? checks.find((item) => String(item.id) === routine.ref) : undefined;
    if (last && !last.seen && (last.result === "failed" || last.result === "needs_you")) {
      view.needs.push({ ...row, key: `needs-${routine.id}`, at: last.time, state: last.result === "failed" ? "failed" : "asks", reason: last.summary ?? "", session: last.session ?? null });
    } else if (routine.enabled && check?.state === "failing") {
      view.needs.push({ ...row, key: `needs-${routine.id}`, at: check.last_checked ?? null, state: "down", reason: check.last_result ?? "" });
    }
    for (const mark of marks) {
      if (mark.routine === routine.id && (mark.state === "running" || mark.state === "queued")) view.today.push({ ...row, key: `run-${mark.run ?? mark.time}`, at: mark.time, state: mark.state, session: mark.session ?? null });
    }
    if (!routine.enabled) view.paused += routine.over ? 0 : 1;
    else if (routine.kind !== "time") view.waiting.push({ ...row, key: `routine-${routine.id}`, state: "waiting", waits: routine.waits_text ?? "", icon: routine.kind === "check" ? "globe" : "fromEmail" });
    else if (routine.next_run) plan({ ...row, key: `routine-${routine.id}`, at: routine.next_run, state: "upcoming" });
  }
  for (const wakeup of wakeups) {
    const row = { ...plain, of: { wakeup }, key: `wakeup-${wakeup.id}`, name: wakeup.task_title || wakeup.title, session: wakeup.session };
    if (wakeup.status === "missed" || wakeup.status === "failed") view.needs.push({ ...row, at: wakeup.due, state: wakeup.status, reason: wakeup.error ?? "" });
    else if (wakeup.status === "running" || wakeup.status === "queued") view.today.push({ ...row, at: wakeup.due ?? new Date(now).toISOString(), state: wakeup.status });
    // With a time as well, it has its place in the day.
    else if (wakeup.waits_for && !wakeup.due) view.waiting.push({ ...row, state: "waiting", waits: wakeup.waits_text ?? "", icon: wakeup.waits_for.on === "mail" ? "fromEmail" : "chat" });
    else if (wakeup.status === "waiting" && wakeup.due) plan({ ...row, at: wakeup.due, state: "upcoming" });
  }
  for (const prep of preps(schedules)) {
    if (prep.enabled === false) view.paused += 1;
    else if (prep.next_run) plan({ ...plain, of: { prep }, key: `prep-${prep.id}`, name: prep.title, at: prep.next_run, state: "upcoming" });
  }
  // What's running leads, then the soonest.
  view.today.sort((a, b) => Number(a.state === "upcoming") - Number(b.state === "upcoming") || byTime(a, b));
  view.later.sort(byTime);
  view.needs.sort((a, b) => byTime(b, a));
  return view;
}

/** What comes next, today or later: the one red line. */
export const nextOf = (view: DayView) => [...view.today, ...view.later].find((item) => item.state === "upcoming");

export interface Spot<T> {
  at: number;
  marks: T[];
}

// Closer than this, two marks would touch.
const APART = 30;

/** Marks in time order, standing side by side where there's room and on each other where there
 *  isn't. What's done and what's to come never share a column, so now stays between them. */
export function columnsOf<T extends { time: string; state: DayMark["state"] }>(marks: readonly T[]): Spot<T>[] {
  const spots: Spot<T>[] = [];
  let ahead = false;
  for (const mark of [...marks].sort((a, b) => Date.parse(a.time) - Date.parse(b.time))) {
    const at = partOfDay(mark.time);
    const last = spots.at(-1);
    const coming = mark.state === "upcoming";
    if (last && ahead === coming && (at - last.at) * MINUTES < APART) last.marks.push(mark);
    else spots.push({ at, marks: [mark] });
    ahead = coming;
  }
  return spots;
}
