"use client";

import { useRouter } from "next/navigation";
import type { Task } from "@/ui/client/contracts.generated";
import { usePlanTask, useRestoreTask } from "@/ui/client/tasks";
import { useRemoveTask } from "@/ui/client/work";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";

export const taskHref = (id: number) => `/planner?task=${id}`;

/** What can be done with one of Posty's tasks, wherever its line shows. */
export function useTaskMenu(): (task: Task) => MenuItem[] {
  const router = useRouter();
  const toast = useToast();
  const plan = usePlanTask();
  const remove = useRemoveTask();
  const restore = useRestoreTask();
  const failed = { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };
  return (task) => {
    const over = task.status === "done" || task.status === "stopped";
    return [
      ...(task.started && task.start_at && !over ? [{ id: "now", label: t("task.startNow"), icon: "play" as const, onSelect: () => plan.mutate({ id: task.id, start_at: null }, failed) }] : []),
      { id: "details", label: t("work.menu.details"), icon: "file", onSelect: () => router.push(taskHref(task.id)) },
      { id: "remove", label: t(over ? "todo.menu.remove" : "task.cancel"), icon: "trash", danger: true, divider: true, onSelect: () => remove.mutate(task.id, { ...failed, onSuccess: () => toast({ title: t(over ? "todo.said.removed" : "task.said.cancelled"), action: { label: t("todo.undo"), run: () => restore.mutate(task.id, failed) } }) }) },
    ];
  };
}
