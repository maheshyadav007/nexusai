import type { UIMessage } from "ai";
import type { Task } from "@/ui/client/contracts.generated";
import { taskState } from "@/ui/client/workRows";
import { timeOf } from "@/ui/features/assistant/parts";

/** Where each task stands in the chat it was asked for in: at the answer that set it up while it
 *  goes on, last while it waits for the person, and once done where the chat was by then. In its
 *  own chat it's always last. */
export function placeTasks(tasks: readonly Task[], messages: readonly UIMessage[], session: string) {
  const after = new Map<number, Task[]>();
  const end: Task[] = [];
  const setUpAt = (task: Task) => messages.findIndex((message) => message.parts.some((part) => part.type === "tool-propose_task" && String((part as { output?: unknown }).output ?? "").includes(`[task:${task.id}]`)));
  const doneAt = (task: Task) => messages.findLastIndex((message) => { const time = timeOf(message); return Boolean(time && task.completed && Date.parse(time) <= Date.parse(task.completed)); });
  for (const task of tasks) {
    const state = taskState(task);
    const at = task.chat === session || state === "asks" ? -1 : state === "done" || state === "canceled" ? doneAt(task) : setUpAt(task);
    if (at < 0 || at === messages.length - 1) end.push(task);
    else after.set(at, [...(after.get(at) ?? []), task]);
  }
  return { after, end };
}
