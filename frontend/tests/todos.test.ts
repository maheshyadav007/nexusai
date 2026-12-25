import { describe, expect, it } from "vitest";
import type { Reminder, Task, TodoPin } from "@/ui/client/contracts.generated";
import { groupsOf, movedTo, NO_DATE, repeatChoice, suggestionsOf, todosOf, todoView, twoWeeks, waitedDays, withDay, withDone, withRepeat, withTime } from "@/ui/client/todos";

const NOW = "2026-12-24T12:00";
const TODAY = "2026-12-24";
let id = 0;
const task = (more: Partial<Task>): Task => ({ id: ++id, title: "Task", notes: "", status: "todo", due: null, thread: null, source: "user", proposed: false, created: "2026-12-01T09:00:00Z", ...more });
const reminder = (more: Partial<Reminder>): Reminder => ({ id: ++id, title: "Reminder", when: "2026-12-24T15:00", repeat: "none", thread: null, task: null, source: "user", proposed: false, fired: false, ...more });
const pin = (more: Partial<TodoPin>): TodoPin => ({ id: ++id, room: null, person: "", name: "", created: "x", ...more });
const names = (rows: readonly { title: string }[]) => rows.map((row) => row.title);

describe("the To do page", () => {
  it("puts late first, then what has no time, then by time, and names the next one", () => {
    const view = todoView(todosOf(
      [task({ title: "today", due: TODAY }), task({ title: "late", due: "2026-12-22" }), task({ title: "later", due: "2026-12-28" }), task({ title: "none" }), task({ title: "maybe", proposed: true }), task({ title: "done", status: "done", completed: new Date(2026, 11, 24, 9).toISOString() })],
      [reminder({ title: "at six", when: "2026-12-24T18:00" }), reminder({ title: "at three" }), reminder({ title: "passed", when: "2026-12-24T09:00", fired: true })],
      TODAY,
    ), NOW);
    expect(names(view.today)).toEqual(["late", "passed", "today", "at three", "at six"]);
    expect([names(view.later), names(view.undated), names(view.suggested), view.doneToday, view.next?.title]).toEqual([["later"], ["none"], ["maybe"], 1, "at three"]);
  });

  it("shows a daily reminder that rang for its day only, and a weekly one until it's ticked", () => {
    const at = (repeat: Reminder["repeat"], rang: string) => todosOf([], [reminder({ repeat, rang, when: "2026-12-30T09:00" })], TODAY)[0]!.day;
    expect(at("day", "2026-12-24T09:00")).toBe(TODAY);
    expect(at("day", "2026-12-23T09:00")).toBe("2026-12-30");
    expect(at("week", "2026-12-23T09:00")).toBe("2026-12-23");
  });

  it("makes a task and its reminder one to-do", () => {
    const ship = task({ title: "Ship", due: TODAY });
    const todos = todosOf([ship], [reminder({ task: ship.id }), reminder({ title: "of a removed task", task: 9999 })], TODAY);
    expect(todos.map((todo) => [todo.title, todo.time])).toEqual([["Ship", "15:00"], ["of a removed task", "15:00"]]);
  });

  it("groups only by what's pinned, once each, under the room before the person", () => {
    const todos = todosOf([task({ title: "both", room: 1, asked_by: " ravi  Shankar" }), task({ title: "mail", asked_by: "Ravi Shankar" }), task({ title: "else", asked_by: "Ravi" })], [], TODAY);
    const groups = groupsOf(todos, [pin({ name: "Ravi Shankar" }), pin({ room: 1, name: "plm-core" }), pin({ room: 2, name: "quiet" })]);
    expect(groups.map((group) => names(group.todos))).toEqual([["mail"], ["both"], []]);
  });

  it("draws two weeks from Monday, the done on the day they were finished", () => {
    const days = twoWeeks(todosOf([task({ due: "2026-12-22" }), task({ due: "2027-01-03" }), task({ due: "2026-12-30", status: "done", completed: new Date(2026, 11, 21, 9).toISOString() })], [], TODAY), NOW);
    expect([days[0]!.day, days[13]!.day]).toEqual(["2026-12-21", "2027-01-03"]);
    expect(days.flatMap((day) => day.todos.map((one) => [day.day, one.tone]))).toEqual([["2026-12-21", "past"], ["2026-12-22", "problem"], ["2027-01-03", "ahead"]]);
  });

  it("makes the same suggestion from several mails one line, and keeps past dates apart", () => {
    const offer = (title: string, due: string | null) => task({ title, due, proposed: true });
    const found = suggestionsOf(todosOf([offer("Give the driver the code", null), offer(" give the  driver the code", null), offer("Pack the return", "2026-12-13"), offer("Sofa slot", TODAY), offer("Keep Apple", "2026-12-27")], [], TODAY), TODAY);
    expect(found.undated.map((one) => [one.todo.title, one.twins.length])).toEqual([["Give the driver the code", 1]]);
    expect([found.past, found.today, found.later].map((rows) => names(rows.map((one) => one.todo)))).toEqual([["Pack the return"], ["Sofa slot"], ["Keep Apple"]]);
    expect(found.count).toBe(3);
  });

  it("puts what was finished today in its place in the same list, and nothing older", () => {
    const done = (title: string, day: number, more: Partial<Task> = {}) => task({ title, status: "done", completed: new Date(2026, 11, day, 9).toISOString(), ...more });
    const view = todoView(todosOf([task({ title: "late", due: "2026-12-22" }), done("yesterday", 23), done("finished", 24)], [reminder({ title: "at three" })], TODAY), NOW);
    expect(names(withDone(view, NOW))).toEqual(["late", "finished", "at three"]);
  });

  it("keeps a time when moved, and gives an hour when that time has passed today", () => {
    expect(movedTo("2026-12-28", "09:00", NOW)).toEqual({ due: "2026-12-28", time: "09:00" });
    expect(movedTo(TODAY, "09:00", NOW)).toEqual({ due: TODAY, time: "13:00" });
    expect(movedTo(TODAY, "09:00", "2026-12-24T23:30")).toEqual({ due: TODAY, time: "23:55" });
    expect(movedTo(null, "09:00", NOW)).toEqual({ due: null, time: null });
  });

  it("fills in what a time or a repeat needs, and drops it with the date", () => {
    expect(withTime(NO_DATE, "15:00", NOW).due).toBe(TODAY);
    expect(withTime(NO_DATE, "09:00", NOW).due).toBe("2026-12-25");
    const weekdays = withRepeat(NO_DATE, "weekdays", TODAY);
    expect([weekdays.due, weekdays.time, weekdays.repeat, repeatChoice(weekdays)]).toEqual([TODAY, "09:00", "day", "weekdays"]);
    expect(withRepeat(weekdays, "days", TODAY).days).toEqual([0, 1, 2, 3, 4]);
    expect(withRepeat(NO_DATE, "days", TODAY).days).toEqual([3]);
    expect(withDay(weekdays, null)).toEqual(NO_DATE);
    expect(withTime(weekdays, null, NOW)).toEqual({ ...NO_DATE, due: TODAY });
  });

  it("counts waiting from two days, only when someone asked", () => {
    const waited = (more: Partial<Task>) => waitedDays(todosOf([task(more)], [], TODAY)[0]!, Date.parse("2026-12-24T12:00:00Z"));
    expect([waited({ asked_by: "Jin", asked_at: "2026-12-21T09:00:00Z" }), waited({ asked_by: "Jin", asked_at: "2026-12-23T09:00:00Z" }), waited({ asked_at: "2026-12-01T09:00:00Z" })]).toEqual([3, 0, 0]);
  });
});
