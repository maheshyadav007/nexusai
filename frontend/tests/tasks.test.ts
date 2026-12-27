import { describe, expect, it } from "vitest";
import type { Task, TaskMessage, WorkStep } from "@/ui/client/contracts.generated";
import { currentStep, goalWords, isSetUp, messagesOf, names, nextIs, owing, quietOnes, yesStep } from "@/ui/client/tasks";

const people = [{ id: 1, name: "Ravi" }, { id: 2, name: "Ana" }, { id: 3, name: "Kim" }];
const step = (id: number, more: Partial<WorkStep> = {}): WorkStep => ({ id, text: `Step ${id}`, state: "pending", ...more });
const message = (id: number, more: Partial<TaskMessage> = {}): TaskMessage => ({ id, kind: "mail", to_name: "Ravi", text: "Hi", state: "ready", created: "2026-12-26T10:00:00Z", step: 1, people: [1], ...more });
const task = (more: Partial<Task> = {}): Task => ({ id: 1, title: "Budget", notes: "", status: "in_progress", due: null, thread: null, source: "user", proposed: false, created: "2026-12-26T10:00:00Z", done_by: "posty", started: "2026-12-26T10:00:00Z", people, steps: [step(1, { person: 1 }), step(2, { person: 2 }), step(3)], ...more });

describe("a task with steps", () => {
  it("says what has to be true as the end of a sentence", () => {
    expect(goalWords("One table with a number each")).toBe("one table with a number each");
    expect(goalWords("Done when the deck is signed")).toBe("the deck is signed");
    expect(goalWords("Priya says yes")).toBe("Priya says yes");
  });

  it("is only one with steps", () => {
    expect(isSetUp(task())).toBe(true);
    expect(isSetUp(task({ steps: [] }))).toBe(false);
  });

  it("points at the step Posty is on, and at none before Start or once it's the person's", () => {
    expect(currentStep(task())?.id).toBe(1);
    expect(currentStep(task({ steps: [step(1, { state: "done" }), step(2), step(3, { state: "in_progress" })] }))?.id).toBe(3);
    expect(currentStep(task({ started: null }))).toBeUndefined();
    expect(currentStep(task({ done_by: "me" }))).toBeUndefined();
  });

  it("takes a yes for a step only when that step is what it asks for, not a tool or a question", () => {
    const steps = [step(1, { state: "done" }), step(2, { waits_for: { on: "you" } })];
    expect(yesStep(task({ steps, needs: "Step 2" }))?.id).toBe(2);
    expect(yesStep(task({ steps, needs: "It has a question for you." }))).toBeUndefined();
  });

  it("shows every message that waits, also one whose step is gone or done", () => {
    const messages = [message(10), message(11, { step: 99 }), message(12, { step: 2, state: "sent", sent: "2026-12-26T11:00:00Z" }), message(13, { step: null, state: "sent" })];
    const one = task({ messages });
    expect(messagesOf(one, one.steps![0]!).map((found) => found.id)).toEqual([10, 11]);
    expect(messagesOf(one, one.steps![1]!).map((found) => found.id)).toEqual([12]);
    expect(messagesOf(task({ messages, steps: [step(1, { state: "done" }), step(2)] }), step(2)).map((found) => found.id)).toEqual([10, 11, 12]);
  });

  it("knows who still owes an answer and who has been written to", () => {
    const one = task({ messages: [message(1, { state: "sent", sent: "2026-12-26T11:00:00Z" })] });
    expect(names(owing(one))).toBe("Ravi and Ana");
    expect(names(owing(one), "disjunction")).toBe("Ravi or Ana");
    expect(names(quietOnes(one))).toBe("Ravi");
  });

  it("reminds twice at most, then says it will tell the person", () => {
    const steps = [step(1, { person: 1 })];
    const reminder = (id: number) => message(id, { reminder: true, state: "sent", sent: "2026-12-26T11:00:00Z" });
    const nudge_at = "2026-12-29T10:00";
    expect(nextIs(task({ steps, nudge_at, messages: [reminder(1)] }))).toBe("remind");
    expect(nextIs(task({ steps, nudge_at, messages: [reminder(1), reminder(2)] }))).toBe("tell");
    expect(nextIs(task({ steps, nudge_at: null }))).toBeNull();
    expect(nextIs(task({ steps: [step(1, { person: 1, state: "done" })], nudge_at }))).toBeNull();
  });
});
