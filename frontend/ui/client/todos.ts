import type { Reminder, Task, TodoPin } from "./contracts.generated";
import { isoDay } from "./clock";

/** A task or a reminder, as the To do page shows it: a day, maybe a time, and who asked. */
export interface Todo {
  key: string;
  kind: "task" | "reminder";
  id: number;
  title: string;
  notes: string;
  /** Local, as yyyy-mm-dd and HH:MM. */
  day: string | null;
  time: string | null;
  completed: string | null;
  proposed: boolean;
  repeats: boolean;
  row: Task | Reminder;
  /** Its own time, or the next reminder a task has beside it. */
  timer: Reminder | null;
}

const DAY = 86_400_000;
/** A name as pins compare it, the same as person_key in the backend. */
export const personKey = (name: string | null | undefined) => (name ?? "").trim().replace(/\s+/g, " ").toLowerCase();
/** A moment in local time, as yyyy-mm-ddTHH:MM. */
export const localNow = (moment: number) => { const date = new Date(moment); return `${isoDay(date)}T${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`; };
/** What puts a moment on a local day. */
export const dayOf = (moment: string) => isoDay(new Date(moment));
export const addDays = (day: string, count: number) => {
  const date = new Date(`${day}T12:00`);
  date.setDate(date.getDate() + count);
  return isoDay(date);
};

/** A repeating one shows the time that rang until it's ticked. A daily one's gives way the next day,
 *  so missed ones never pile up; a weekly or a rarer one stays, late. */
function shownTime(reminder: Reminder, today: string): string {
  const { rang, repeat, when } = reminder;
  if (!rang || reminder.completed) return when;
  return rang.slice(0, 10) === today || repeat === "week" || repeat === "month" || repeat === "year" ? rang : when;
}

export function todosOf(tasks: readonly Task[], reminders: readonly Reminder[], today: string): Todo[] {
  const known = new Set(tasks.map((task) => task.id));
  const beside = new Map<number, Reminder>();
  for (const reminder of reminders) {
    if (reminder.task === null || !known.has(reminder.task) || reminder.completed) continue;
    const held = beside.get(reminder.task);
    if (!held || reminder.when < held.when) beside.set(reminder.task, reminder);
  }
  const ofTask = (task: Task): Todo => {
    const timer = beside.get(task.id) ?? null;
    // Its day is the task's own. The reminder's time counts only on that day.
    const time = timer && (!task.due || timer.when.startsWith(task.due)) ? timer.when.slice(11, 16) : null;
    return { key: `task-${task.id}`, kind: "task", id: task.id, title: task.title, notes: task.notes, day: task.due ?? (timer ? timer.when.slice(0, 10) : null), time, completed: task.status === "done" || task.status === "stopped" ? (task.completed ?? task.updated ?? task.created) : null, proposed: task.proposed, repeats: false, row: task, timer };
  };
  const ofReminder = (reminder: Reminder): Todo => {
    const at = shownTime(reminder, today);
    return { key: `reminder-${reminder.id}`, kind: "reminder", id: reminder.id, title: reminder.title, notes: reminder.notes ?? "", day: at.slice(0, 10), time: at.slice(11, 16), completed: reminder.completed ?? null, proposed: reminder.proposed, repeats: reminder.repeat !== "none", row: reminder, timer: reminder };
  };
  return [...tasks.map(ofTask), ...reminders.filter((reminder) => reminder.task === null || !known.has(reminder.task)).map(ofReminder)];
}

export const momentOf = (todo: Todo) => (todo.day ? `${todo.day}T${todo.time ?? "24:00"}` : "9");
export const byTime = (a: Todo, b: Todo) => momentOf(a).localeCompare(momentOf(b)) || a.row.id - b.row.id;

/** Past its day, or past its time today. `now` is local, as yyyy-mm-ddTHH:MM. */
/** Its day has passed. One for earlier today is late, but still today's. */
export const isOverdue = (todo: Todo, today: string) => !todo.completed && todo.day !== null && todo.day < today;
export const isLate = (todo: Todo, now: string) => !todo.completed && todo.day !== null && (todo.day < now.slice(0, 10) || (todo.time !== null && `${todo.day}T${todo.time}` < now));

export interface TodoView {
  today: Todo[];
  suggested: Todo[];
  later: Todo[];
  undated: Todo[];
  /** Newest first. */
  done: Todo[];
  doneToday: number;
  /** The next one with a time, today. */
  next: Todo | undefined;
}

export function todoView(todos: readonly Todo[], now: string): TodoView {
  const today = now.slice(0, 10);
  const open = todos.filter((todo) => !todo.completed && !todo.proposed);
  const late = (todo: Todo) => (isLate(todo, now) ? 0 : 1);
  const due = open.filter((todo) => todo.day !== null && todo.day <= today).sort((a, b) => late(a) - late(b) || untimedFirst(a, b) || byTime(a, b));
  const done = todos.filter((todo) => todo.completed && !todo.proposed).sort((a, b) => Date.parse(b.completed as string) - Date.parse(a.completed as string));
  return {
    today: due,
    suggested: todos.filter((todo) => todo.proposed && !todo.completed).sort(byTime),
    later: open.filter((todo) => todo.day !== null && todo.day > today).sort(byTime),
    undated: open.filter((todo) => todo.day === null).sort((a, b) => b.row.id - a.row.id),
    done,
    doneToday: done.filter((todo) => dayOf(todo.completed as string) === today).length,
    next: due.find((todo) => todo.time !== null && !isLate(todo, now)),
  };
}

/** Today with what was finished in it, each where it was: late, then any time, then by the clock. */
export function withDone({ today, done, doneToday }: TodoView, now: string): Todo[] {
  const rank = (todo: Todo) => (isLate(todo, now) ? 0 : todo.time === null ? 1 : 2);
  return [...today, ...done.slice(0, doneToday)].sort((a, b) => rank(a) - rank(b) || (rank(a) === 2 ? (a.time as string).localeCompare(b.time as string) : 0));
}

/** One suggestion, and the same one found in other mail. */
export interface Suggestion {
  todo: Todo;
  twins: Todo[];
}

/** What's suggested, by day like the to-dos themselves; the same words for the same day are one.
 *  What was for a day that has passed is apart. */
export function suggestionsOf(suggested: readonly Todo[], today: string) {
  const found = new Map<string, Suggestion>();
  for (const todo of suggested) {
    const key = `${todo.day ?? ""} ${personKey(todo.title)}`;
    const held = found.get(key);
    if (held) held.twins.push(todo);
    else found.set(key, { todo, twins: [] });
  }
  const all = [...found.values()];
  const past = all.filter(({ todo }) => todo.day !== null && todo.day < today);
  return {
    today: all.filter(({ todo }) => todo.day === today),
    later: all.filter(({ todo }) => todo.day !== null && todo.day > today),
    undated: all.filter(({ todo }) => todo.day === null),
    past,
    count: all.length - past.length,
  };
}

/** Within today, what has no time comes before what does, as it can be done now. */
const untimedFirst = (a: Todo, b: Todo) => (a.day === b.day ? Number(a.time !== null) - Number(b.time !== null) : 0);

export interface TodoGroup {
  pin: TodoPin;
  todos: Todo[];
}

/** The pin a to-do sits under: its room's, else its asker's. */
export function pinOf(todo: Todo, pins: readonly TodoPin[]): TodoPin | undefined {
  const who = personKey(todo.row.asked_by);
  return pins.find((pin) => pin.room !== null && pin.room === (todo.row.room ?? undefined)) ?? pins.find((pin) => pin.room === null && who !== "" && personKey(pin.name) === who);
}

export function groupsOf(todos: readonly Todo[], pins: readonly TodoPin[], done = false): TodoGroup[] {
  const groups = pins.map((pin): TodoGroup => ({ pin, todos: [] }));
  for (const todo of [...todos].sort(byTime)) {
    if ((todo.completed && !done) || todo.proposed) continue;
    const pin = pinOf(todo, pins);
    groups.find((group) => group.pin === pin)?.todos.push(todo);
  }
  return groups;
}

export type TodoTone = "past" | "problem" | "next" | "ahead" | "suggested";

/** Two weeks from this week's Monday, with what's on each day: late, next or ahead, then done. Or,
 *  `proposed`, what's suggested for each. */
export function twoWeeks(todos: readonly Todo[], now: string, next?: Todo, proposed = false): { day: string; todos: { todo: Todo; tone: TodoTone }[] }[] {
  const today = now.slice(0, 10);
  const monday = addDays(today, -((new Date(`${today}T12:00`).getDay() + 6) % 7));
  const days = Array.from({ length: 14 }, (_, index) => ({ day: addDays(monday, index), todos: [] as { todo: Todo; tone: TodoTone }[] }));
  for (const todo of [...todos].sort(byTime)) {
    // Only what's left to do, so the week reads the same with finished ones shown or not.
    if (todo.proposed !== proposed || todo.completed) continue;
    const tone = proposed ? "suggested" : isLate(todo, now) ? "problem" : todo === next ? "next" : "ahead";
    days.find((one) => one.day === todo.day)?.todos.push({ todo, tone });
  }
  return days;
}

/** How long someone has waited, once it's two days. */
export function waitedDays(todo: Todo, now: number): number {
  const { asked_at, asked_by } = todo.row;
  if (!asked_at || !asked_by) return 0;
  const days = Math.floor((now - Date.parse(asked_at)) / DAY);
  return days >= 2 ? days : 0;
}

/** Dropped on a day: a time stays, unless it has already passed today; then an hour from now. */
export function movedTo(day: string | null, time: string | null, now: string): { due: string | null; time: string | null } {
  if (!day || !time || `${day}T${time}` >= now) return { due: day, time: day ? time : null };
  if (day < now.slice(0, 10)) return { due: day, time };
  const [hour = 0, minute = 0] = now.slice(11).split(":").map(Number);
  // Up to the next five minutes, and never past midnight.
  const at = Math.min(Math.ceil((hour * 60 + minute + 60) / 5) * 5, 23 * 60 + 55);
  return { due: day, time: `${String(Math.floor(at / 60)).padStart(2, "0")}:${String(at % 60).padStart(2, "0")}` };
}

export type RepeatChoice = "none" | "day" | "weekdays" | "week" | "month" | "year" | "days" | "interval";

/** When a to-do is, as the picker holds it. */
export interface When {
  due: string | null;
  time: string | null;
  early_minutes: number;
  repeat: Reminder["repeat"];
  every_minutes: number | null;
  days: Reminder["days"];
  until: string | null;
}

export const NO_DATE: When = { due: null, time: null, early_minutes: 0, repeat: "none", every_minutes: null, days: null, until: null };

export function whenOf(todo: Todo): When {
  const reminder = todo.kind === "reminder" ? (todo.row as Reminder) : null;
  return { ...NO_DATE, due: todo.day, time: todo.time, early_minutes: todo.timer?.early_minutes ?? 0, ...(reminder ? { repeat: reminder.repeat, every_minutes: reminder.every_minutes ?? null, days: reminder.days ?? null, until: reminder.until ?? null } : {}) };
}

const WEEKDAYS = "0,1,2,3,4";
export function repeatChoice({ repeat, days }: Pick<When, "repeat" | "days">): RepeatChoice {
  if (repeat === "day" && days?.length) return days.join() === WEEKDAYS ? "weekdays" : "days";
  return repeat;
}

export const MORNING = "09:00";

/** A repeat chosen, with the time and day it needs filled in where the person sees them. */
export function withRepeat(when: When, choice: RepeatChoice, today: string): When {
  if (choice === "none") return { ...when, repeat: "none", every_minutes: null, days: null, until: null };
  const due = when.due ?? today;
  const own = ((new Date(`${due}T12:00`).getDay() + 6) % 7) as NonNullable<When["days"]>[number];
  return {
    ...when,
    due,
    time: when.time ?? MORNING,
    repeat: choice === "weekdays" || choice === "days" ? "day" : choice,
    every_minutes: choice === "interval" ? (when.every_minutes ?? 60) : null,
    days: choice === "weekdays" ? [0, 1, 2, 3, 4] : choice === "days" ? (when.days?.length ? when.days : [own]) : choice === "interval" ? when.days : null,
  };
}

/** A time chosen puts it on a day; taken away, what needs a time goes with it. */
export function withTime(when: When, time: string | null, now: string): When {
  if (!time) return { ...NO_DATE, due: when.due };
  const today = now.slice(0, 10);
  return { ...when, time, due: when.due ?? (time > now.slice(11) ? today : addDays(today, 1)) };
}

export const withDay = (when: When, due: string | null): When => (due ? { ...when, due } : NO_DATE);

/** When it rings, if that's earlier than its time. */
export function ringsAt({ due, time, early_minutes }: Pick<When, "due" | "time" | "early_minutes">): Date | null {
  return due && time && early_minutes ? new Date(new Date(`${due}T${time}`).getTime() - early_minutes * 60_000) : null;
}
