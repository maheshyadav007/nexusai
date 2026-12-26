import type { UIMessage } from "ai";
import type { Task } from "@/ui/client/contracts.generated";

/** Where each task's card stands: one that hasn't started at the answer that set it up, one worked on
 *  in this chat last. Once started in a session of its own it's that session's lines instead. */
export function placeTasks(tasks: readonly Task[], messages: readonly UIMessage[], session: string) {
  const after = new Map<number, Task[]>();
  const end: Task[] = [];
  const setUpAt = (task: Task) => messages.findIndex((message) => message.parts.some((part) => part.type === "tool-propose_task" && String((part as { output?: unknown }).output ?? "").includes(`[task:${task.id}]`)));
  for (const task of tasks) {
    if (task.chat !== session && task.started) continue;
    const at = task.chat === session ? -1 : setUpAt(task);
    if (at < 0 || at === messages.length - 1) end.push(task);
    else after.set(at, [...(after.get(at) ?? []), task]);
  }
  return { after, end };
}
