import type { RoutineRow, SessionRow, Task, TeamTask, WakeUp } from "./contracts.generated";
import { isManagedSession, useAllWakeUps, useSessions } from "./sessions";
import { isSetUp } from "./tasks";
import { useRoutines, useTasks, useTeamTasks } from "./work";

// Everything Posty and the agents have in hand, once each, for Agents › Work and the count beside
// Agents in the left bar: what's asked for, what's being done, what's up next and what's done.

export type WorkState = "asks" | "working" | "next" | "done" | "paused" | "stopped" | "notAccepted" | "canceled";
const STATES: Readonly<Record<string, WorkState>> = {
  queued: "working",
  working: "working",
  waiting_event: "working",
  input_required: "asks",
  reported: "done",
  verified: "done",
  blocked: "stopped",
  failed: "stopped",
  rejected: "notAccepted",
  canceled: "canceled",
  paused: "paused",
  waiting_budget: "paused",
};
/** Where a piece of work is. Its agent waiting for a click in its own chat asks too. */
export const workState = (task: Pick<TeamTask, "state">, waiting = false): WorkState => (waiting ? "asks" : (STATES[task.state] ?? "working"));

const STAGES: Readonly<Record<NonNullable<Task["stage"]>, WorkState>> = { planned: "next", working: "working", waiting_you: "asks", waiting_others: "next" };
/** Where one of Posty's tasks is. One that's set up and not started waits for Start. */
export function taskState(task: Task): WorkState {
  if (task.status === "done") return "done";
  if (task.status === "stopped") return "canceled";
  return task.started && task.stage ? STAGES[task.stage] : "asks";
}
const isPostys = (task: Task) => isSetUp(task) && (task.done_by === "posty" || Boolean(!task.started && task.proposed && task.set_up_in));

export type WorkRow = { key: string; time: string; state: WorkState; title: string; session: string | null } & (
  | { kind: "team"; task: TeamTask; team: readonly TeamTask[] }
  | { kind: "chat"; agent: string }
  | { kind: "task"; task: Task }
  | { kind: "wakeup"; wakeup: WakeUp }
  | { kind: "routine"; routine: RoutineRow }
);

const chatState = (row: SessionRow): WorkState => (row.status === "waiting" ? "asks" : row.status === "running" || row.status === "queued" ? "working" : row.status === "failed" ? "stopped" : "done");
const wakeState = ({ status }: WakeUp): WorkState => (status === "failed" || status === "missed" ? "asks" : status === "running" || status === "queued" ? "working" : "next");

export function workRows({ given, sessions, tasks, wakeups, routines }: { given: readonly TeamTask[]; sessions: readonly SessionRow[]; tasks: readonly Task[]; wakeups: readonly WakeUp[]; routines: readonly RoutineRow[] }): WorkRow[] {
  const waits = new Set(sessions.filter((row) => row.status === "waiting").map((row) => row.id));
  const waiting = (session: string | null | undefined) => Boolean(session && waits.has(session));
  const known = new Set(given.map((task) => task.id));
  const own = tasks.filter(isPostys);
  const asked = routines.filter(({ last_run: last }) => last && !last.seen && (last.result === "failed" || last.result === "needs_you"));
  // A chat that belongs to one of these is that one's, not a line of its own.
  const taken = new Set<string | null | undefined>([...given.map((task) => task.owner_session), ...own.map((task) => task.chat), ...asked.map((routine) => routine.last_run?.session)]);
  const shown = new Set(sessions.map((row) => row.id));
  return [
    // A team's parts are inside the chat of the one leading them, so only whole pieces are listed.
    ...given.filter((task) => !task.parent || !known.has(task.parent)).map((task): WorkRow => {
      const team = given.filter((one) => one.parent === task.id).reverse();
      return { kind: "team", key: `team-${task.id}`, time: task.updated, state: workState(task, waiting(task.owner_session) || team.some((one) => waiting(one.owner_session))), title: task.objective, session: task.owner_session ?? null, task, team };
    }),
    ...own.map((task): WorkRow => ({ kind: "task", key: `task-${task.id}`, time: task.completed ?? task.updated ?? task.created, state: taskState(task), title: task.title, session: (task.started ? task.chat : null) ?? task.set_up_in ?? null, task })),
    ...sessions.filter((row) => !taken.has(row.id) && (row.status === "waiting" || (isManagedSession(row) && !(row.parent_session && shown.has(row.parent_session))))).map((row): WorkRow => ({ kind: "chat", key: row.id, time: row.updated, state: chatState(row), title: row.title, session: row.id, agent: row.agent })),
    ...wakeups.filter((one) => one.task == null).map((wakeup): WorkRow => ({ kind: "wakeup", key: `wakeup-${wakeup.id}`, time: wakeup.due ?? wakeup.set_at, state: wakeState(wakeup), title: wakeup.purpose, session: wakeup.session, wakeup })),
    ...asked.map((routine): WorkRow => ({ kind: "routine", key: `routine-${routine.id}`, time: routine.last_run!.time, state: "asks", title: routine.name, session: routine.last_run!.session ?? null, routine })),
  ].sort((a, b) => b.time.localeCompare(a.time));
}

export function useWorkRows() {
  const given = useTeamTasks(false);
  const sessions = useSessions("");
  const tasks = useTasks(true);
  const wakeups = useAllWakeUps();
  const routines = useRoutines();
  const all = [given, sessions, tasks, wakeups, routines];
  return {
    rows: workRows({ given: given.data?.tasks ?? [], sessions: sessions.data?.sessions ?? [], tasks: tasks.data?.tasks ?? [], wakeups: wakeups.data?.wakeups ?? [], routines: routines.data?.routines ?? [] }),
    isPending: all.some((one) => one.isPending),
    isError: all.some((one) => one.isError),
    refetch: () => all.forEach((one) => void one.refetch()),
  };
}
