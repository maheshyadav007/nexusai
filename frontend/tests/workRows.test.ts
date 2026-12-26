import type { UIMessage } from "ai";
import { describe, expect, it } from "vitest";
import type { RoutineRow, SessionRow, Task, TeamTask, WakeUp } from "@/ui/client/contracts.generated";
import { workRows } from "@/ui/client/workRows";
import { placeTasks } from "@/ui/features/planner/placeTasks";

const task = (id: number, more: Partial<Task> = {}): Task => ({ id, title: `Task ${id}`, notes: "", status: "in_progress", due: null, thread: null, source: "user", proposed: false, created: "2026-12-26T10:00:00Z", done_by: "posty", started: "2026-12-26T10:00:00Z", stage: "working", set_up_in: "asked", chat: `own-${id}`, steps: [{ id: 1, text: "Add it up", state: "pending" }], ...more });
const wakeup = (id: number, more: Partial<WakeUp> = {}): WakeUp => ({ id, session: "asked", title: `Look ${id}`, purpose: `Look at ${id} and say what changed`, due: "2026-12-26T23:00:00Z", set_by: "person", set_at: "2026-12-26T10:00:00Z", set_in_turn: 1, status: "waiting", late: false, error: null, turn: null, ...more });
const chat = (id: string, more: Partial<SessionRow> = {}) => ({ id, title: id, agent: "session", status: "idle", updated: "2026-12-26T10:00:00Z", ...more }) as unknown as SessionRow;
const states = (given: Partial<Parameters<typeof workRows>[0]>) => Object.fromEntries(workRows({ given: [], sessions: [], tasks: [], wakeups: [], routines: [], ...given }).map((row) => [row.key, row.state]));

describe("the work in hand", () => {
  it("has each task once, by what it needs", () => {
    const tasks = [
      task(1, { stage: "planned" }), task(2), task(3, { stage: "waiting_you" }), task(4, { stage: "waiting_others" }), task(5, { status: "done", stage: null }),
      // Set up and waiting for Start; the person's own; and a plain suggestion.
      task(6, { started: null, stage: null, done_by: "me", proposed: true, chat: null }), task(7, { done_by: "me", stage: null }), task(8, { steps: [] }),
    ];
    // Its chat and its wake-ups are the task's, so neither is a line of its own.
    expect(states({ tasks, sessions: [chat("own-3", { status: "waiting" })], wakeups: [wakeup(1, { task: 1 })] })).toEqual({ "task-1": "next", "task-2": "working", "task-3": "asks", "task-4": "next", "task-5": "done", "task-6": "asks" });
  });

  it("has a wake-up alone, a chat that asks and a routine that failed", () => {
    const routine = { id: 9, name: "Report", last_run: { id: 1, time: "2026-12-26T10:00:00Z", status: "failed", result: "failed", seen: false, session: "run" } } as unknown as RoutineRow;
    expect(states({ wakeups: [wakeup(1), wakeup(2, { status: "missed" })], sessions: [chat("idle"), chat("asking", { status: "waiting" }), chat("run", { status: "waiting" })], routines: [routine] })).toEqual({ "wakeup-1": "next", "wakeup-2": "asks", asking: "asks", "routine-9": "asks" });
  });

  it("lists a team by the one leading it, asking when any of them asks", () => {
    const given = [{ id: 1, state: "working", owner: "a", owner_session: "a", objective: "Lead", updated: "2" }, { id: 2, parent: 1, state: "working", owner: "b", owner_session: "b", objective: "Part", updated: "1" }] as unknown as TeamTask[];
    expect(states({ given, sessions: [chat("b", { status: "waiting", agent: "b" })] })).toEqual({ "team-1": "asks" });
  });
});

describe("where a task stands in the chat it was asked for in", () => {
  const said = (time: string, output = ""): UIMessage => ({ id: time, role: "assistant", metadata: { time }, parts: output ? [{ type: "tool-propose_task", toolCallId: "1", state: "output-available", input: {}, output } as unknown as UIMessage["parts"][number]] : [] });
  const messages = [said("2026-12-26T09:00:00Z"), said("2026-12-26T10:00:00Z", 'Saved [task:1] "Spend", 2 steps.'), said("2026-12-26T11:00:00Z"), said("2026-12-26T12:00:00Z")];
  const at = (one: Task, session = "asked") => { const { after, end } = placeTasks([one], messages, session); return end.length ? "end" : [...after.keys()][0]; };

  it("is where it was set up, last while it asks, and where the chat was once it's done", () => {
    expect(at(task(1))).toBe(1);
    expect(at(task(1, { stage: "waiting_you" }))).toBe("end");
    expect(at(task(1, { status: "done", completed: "2026-12-26T11:30:00Z" }))).toBe(2);
    expect(at(task(1, { status: "done", completed: "2026-12-26T13:00:00Z" }))).toBe("end");
    expect(at(task(1), "own-1")).toBe("end");
    // One whose set-up isn't in the messages, such as from before, is still shown.
    expect(at(task(2))).toBe("end");
  });
});
