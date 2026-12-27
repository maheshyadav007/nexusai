"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { command, query } from "./api";
import type { ChangeMessage, ChangeStep, HandTask, PlanTask, Reminder, SendMessages, Task, TaskMessage, TaskPerson, WorkStep } from "./contracts.generated";
import { TODO_KEYS, useCommand, useReady } from "./work";

// Tasks with steps: the person's own, done by them or by Posty (HAND_IT_OVER_PLAN, part B).

export const useSetUpTasks = (session: string) => useReady(["tasks", "set-up", session], () => query("tasks.setUp", { session }));

const KEYS = [...TODO_KEYS, "prepared"];
export const usePlanTask = () => useCommand(KEYS, (input: PlanTask) => command("tasks.plan", input));
export const useChangeStep = () => useCommand(KEYS, (input: ChangeStep) => command("tasks.step", input));
export const useHandTask = () => useCommand(KEYS, (input: HandTask) => command("tasks.hand", input));
export const useRestoreTask = () => useCommand(KEYS, (id: number) => command("tasks.restore", { id }));
export const useDontSend = () => useCommand(KEYS, (id: number) => command("tasks.dontSend", { id }));

// Words changed in a message are saved as its box is left, which pressing Send does too: Send waits
// for that, so what goes out is what was on the screen.
let saving: Promise<unknown> = Promise.resolve();
const saved = async () => {
  const last = saving;
  saving = Promise.resolve();
  await last;
};
export const useChangeMessage = () => useCommand(KEYS, (input: ChangeMessage) => {
  const sent = command("tasks.message", input);
  saving = sent;
  // Reported where it was changed. Send, if it follows, is refused by the same failure.
  sent.catch(() => {});
  return sent;
});
function useAfterSaving<I, R>(run: (input: I) => Promise<R>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (input: I) => {
      await saved();
      return run(input);
    },
    // Also after a failure: some may have gone out.
    onSettled: () => {
      for (const key of KEYS) void client.invalidateQueries({ queryKey: [key] });
    },
  });
}
export const useSendMessages = () => useAfterSaving((ids: number[]) => command("tasks.send", { ids: ids as SendMessages["ids"] }));
export const useStartTask = () => useAfterSaving((id: number) => command("tasks.start", { id }));

/** Whether it has steps, so it opens as a task to work through and not only a line to tick. */
export const isSetUp = (row: Task | Reminder): row is Task => Boolean((row as Task).steps?.length);

const WAITING: readonly TaskMessage["state"][] = ["ready", "held", "failed"];
export const waitsForSend = (message: TaskMessage) => WAITING.includes(message.state);

/** The step being worked on: the one Posty is at, else the first that's left. None before it starts. */
export function currentStep(task: Task): WorkStep | undefined {
  if (!task.started || task.start_at || task.done_by !== "posty" || task.status === "done") return undefined;
  const left = (task.steps ?? []).filter((step) => step.state !== "done");
  return left.find((step) => step.state === "in_progress") ?? left[0];
}

/** The step that's the person's own yes, once it's the one they're asked for. */
export const yesStep = (task: Task): WorkStep | undefined => {
  const step = (task.steps ?? []).find((one) => one.state !== "done");
  return step?.waits_for?.on === "you" && step.text === task.needs ? step : undefined;
};

/** What's shown under each step: messages not sent yet, and those sent while it's still open. One
 *  whose step is gone goes under the step being worked on, so none is ever out of sight. */
export function messagesOf(task: Task, step: WorkStep): TaskMessage[] {
  if (step.state === "done") return [];
  const steps = task.steps ?? [];
  const home = currentStep(task) ?? steps.find((one) => one.state !== "done");
  const open = new Set(steps.filter((one) => one.state !== "done").map((one) => one.id));
  return (task.messages ?? []).filter((message) => message.step === step.id || (step.id === home?.id && waitsForSend(message) && !open.has(message.step ?? 0)));
}

/** Whose answer a task still needs, each once. */
export function owing(task: Task): TaskPerson[] {
  const open = new Set((task.steps ?? []).filter((step) => step.state !== "done" && step.person).map((step) => step.person));
  return (task.people ?? []).filter((person) => open.has(person.id));
}

/** The people who were written to and haven't answered with what's needed. */
export function quietOnes(task: Task): TaskPerson[] {
  return owing(task).filter((person) => (task.messages ?? []).some((message) => message.sent && message.people?.includes(person.id)));
}

const MOST_REMINDERS = 2;
/** What happens at the next reminder time: those still quiet are reminded, or, after the most
 *  reminders there are, the person is told. */
export function nextIs(task: Task): "remind" | "tell" | null {
  if (!task.nudge_at || task.status === "done" || !owing(task).length) return null;
  const had = (person: TaskPerson) => (task.messages ?? []).filter((message) => message.reminder && message.state !== "dropped" && message.people?.includes(person.id)).length;
  return owing(task).every((person) => had(person) >= MOST_REMINDERS) ? "tell" : "remind";
}

/** Names as they're said: "Ravi, Ana and Kim". */
export const names = (people: readonly { name: string }[], type: "conjunction" | "disjunction" = "conjunction") => new Intl.ListFormat("en-GB", { type }).format(people.map((person) => person.name));

/** What has to be true, to follow "Done when": without those words again, and not starting a new
 *  sentence. A name keeps its capital. */
export const goalWords = (doneWhen: string) => {
  const words = doneWhen.trim().replace(/^done when\s+/i, "");
  return /^(a|all|an|any|both|each|every|everyone|everything|it|no|nobody|one|some|someone|the|there|they|this|two|three|we|you|your)\b/i.test(words) ? words.charAt(0).toLowerCase() + words.slice(1) : words;
};
