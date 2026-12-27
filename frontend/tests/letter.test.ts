import { describe, expect, it } from "vitest";
import type { MatterRow } from "@/ui/client/contracts.generated";
import type { Todo } from "@/ui/client/todos";
import type { DayItem } from "@/ui/features/agent/routines/dayView";
import type { SetupStep } from "@/ui/features/today/FinishSetup";
import { countOf, needsOf, plainOf, planOf } from "@/ui/features/today/letter/needs";

const matter = (id: number, state: string, work: { kind: string; id: number }[] = []) => ({ id, title: `Matter ${id}`, state, work }) as unknown as MatterRow;
const todo = (id: number, day: string | null, time: string | null = null) => ({ key: `task-${id}`, kind: "task", id, title: `To-do ${id}`, day, time, row: {} }) as unknown as Todo;
const stopped = { key: "needs-1", state: "failed" } as DayItem;
const now = "2026-12-24T10:00";

describe("what needs you on Today", () => {
  const matters = [matter(1, "waiting_on_you", [{ kind: "task", id: 7 }]), matter(2, "waiting_on_others"), matter(3, "waiting_on_you")];

  it("shows each to-do once, and a routine that stopped among the first few", () => {
    const sections = { lead: [{ text: "One", matter: 1 }], new: [{ text: "Two", matter: 2 }], open: [{ text: "Three", matter: 3 }, { text: "Four" }] };
    const needs = needsOf({ sections, matters, stopped: [stopped], todos: [todo(7, "2026-12-24"), todo(8, "2026-12-24"), todo(9, "2026-12-24", "15:00"), todo(10, "2026-12-23", "15:00")], now });
    expect(needs.map((need) => need.key)).toEqual(["line-1-0", "line-2-1", "line-3-2", "needs-1", "line-x-3", "task-8", "task-10"]);
    // What waits on someone else is there to read, not counted as the person's.
    expect(countOf(needs, matters)).toBe(6);
  });

  it("stands in with what waits on the person until there's a brief, and drops what's finished from the count", () => {
    expect(needsOf({ sections: null, matters, stopped: [], todos: [], now }).map((need) => need.key)).toEqual(["line-1-0", "line-3-1"]);
    const done = needsOf({ sections: { lead: [{ text: "One", matter: 1, mark: "done" }], new: [], open: [] }, matters: [], stopped: [], todos: [], now });
    expect(countOf(done, [])).toBe(0);
  });

  it("doesn't count a brief that only says nothing is new, and counts a line about no matter", () => {
    const only = needsOf({ sections: { lead: [{ text: "Nothing new since yesterday." }], new: [], open: [] }, matters: [], stopped: [], todos: [], now });
    expect(only[0]).toMatchObject({ kind: "line", says: true });
    expect(countOf(only, [])).toBe(0);
    const more = needsOf({ sections: { lead: [{ text: "Check your accounts." }], new: [{ text: "Verify the sign-in.", matter: 9 }], open: [] }, matters: [], stopped: [], todos: [], now });
    expect(countOf(more, [])).toBe(2);
  });

  it("puts what setup still needs first, and counts only the steps the person can take", () => {
    const step = (id: string, action?: SetupStep["action"]) => ({ id, title: "start.model.title", detail: "", tone: "waiting", ...(action ? { action } : {}) }) as SetupStep;
    const needs = needsOf({ setup: [step("model", { label: "start.connect", href: "/settings" }), step("reading")], sections: null, matters, stopped: [stopped], todos: [], now });
    expect(needs.map((need) => need.key)).toEqual(["setup-model", "setup-reading", "line-1-0", "line-3-1", "needs-1"]);
    expect(countOf(needs, matters)).toBe(4);
  });

  it("never hides just one line, and ends an opened list", () => {
    const rows = Array.from({ length: 14 }, (_, index) => index);
    expect(planOf(rows.slice(0, 5), 4, 10)).toEqual({ first: [0, 1, 2, 3, 4], rest: [], beyond: [] });
    const plan = planOf(rows, 4, 10);
    expect([plan.first.length, plan.rest.length, plan.beyond.length]).toEqual([4, 6, 4]);
  });

  it("reads a line without its marks", () => {
    expect(plainOf("**Ana wants** the plan. [2](#cite-2)")).toBe("Ana wants the plan.");
    expect(plainOf("Send it [1].")).toBe("Send it.");
  });
});
