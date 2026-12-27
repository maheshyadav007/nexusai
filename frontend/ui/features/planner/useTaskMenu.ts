"use client";

import { useRouter } from "next/navigation";
import type { Task } from "@/ui/client/contracts.generated";
import { usePlanTask, useRestoreTask } from "@/ui/client/tasks";
import { useFinishTodo, useRemoveTask } from "@/ui/client/work";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";

export const taskHref = (id: number) => `/planner?task=${id}`;

/** Marks a task done, with Undo. */
export function useFinishTask(): (task: Task) => void {
  const toast = useToast();
  const { mutate } = useFinishTodo();
  const failed = { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };
  return ({ id }) => mutate({ kind: "task", id, done: true }, { ...failed, onSuccess: () => toast({ title: t("todo.said.done"), action: { label: t("todo.undo"), run: () => mutate({ kind: "task", id, done: false }, failed) } }) });
}

/** What can be done with one of Posty's tasks, wherever its line shows. */
export function useTaskMenu(): (task: Task) => MenuItem[] {
  const router = useRouter();
  const toast = useToast();
  const plan = usePlanTask();
  const finish = useFinishTask();
  const remove = useRemoveTask();
  const restore = useRestoreTask();
  const failed = { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };
  return (task) => {
    const over = task.status === "done" || task.status === "stopped";
    return [
      ...(task.started && task.start_at && !over ? [{ id: "now", label: t("task.startNow"), icon: "play" as const, onSelect: () => plan.mutate({ id: task.id, start_at: null }, failed) }] : []),
      { id: "details", label: t("work.menu.details"), icon: "file", onSelect: () => router.push(taskHref(task.id)) },
      ...(over ? [] : [{ id: "done", label: t("todo.menu.done"), icon: "check" as const, onSelect: () => finish(task) }]),
      { id: "remove", label: t(over ? "todo.menu.remove" : "task.cancel"), icon: "trash", danger: true, divider: true, onSelect: () => remove.mutate(task.id, { ...failed, onSuccess: () => toast({ title: t(over ? "todo.said.removed" : "task.said.cancelled"), action: { label: t("todo.undo"), run: () => restore.mutate(task.id, failed) } }) }) },
    ];
  };
}
