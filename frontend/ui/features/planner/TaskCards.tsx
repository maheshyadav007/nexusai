"use client";

import type { Task } from "@/ui/client/contracts.generated";
import { desktopApi } from "@/ui/client/desktop";
import { useRunTime } from "@/ui/client/format";
import { isSetUp, useRestoreTask, useSetUpTasks } from "@/ui/client/tasks";
import { useRemoveTask } from "@/ui/client/work";
import { useAssistantIfAny } from "@/ui/features/assistant/AssistantProvider";
import { fullChatPath } from "@/ui/features/assistant/newChat";
import { Button } from "@/ui/primitives/Button";
import { StepMark } from "@/ui/primitives/Checkbox";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { Field, FieldRows } from "@/ui/primitives/Field";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { TaskFacts, TaskFoot, TaskGoal, TaskSteps, useNext } from "./TaskParts";
import { useDayWord } from "./words";
import { localNow } from "@/ui/client/todos";
import { useNow } from "@/ui/client/clock";

export const taskHref = (id: number) => `/planner?task=${id}`;

/** A task where it was set up: whole until Start (picture 4), then its steps in the chat it's worked
 *  on in, and one line elsewhere or once it's done. */
function TaskCard({ task, session }: { task: Task; session: string }) {
  const assistant = useAssistantIfAny();
  const dayWord = useDayWord(localNow(useNow()).slice(0, 10));
  const at = useRunTime();
  const next = useNext(task);
  const toast = useToast();
  const remove = useRemoveTask();
  const restore = useRestoreTask();
  const closed = task.status === "done" || task.status === "stopped";
  const failed = { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };
  const change = () => {
    if (assistant) assistant.fill(session, t("task.change.prompt", { name: task.title }));
    else void desktopApi()?.quick?.("open-in-app", fullChatPath(session));
  };
  const frame = "flex flex-col gap-4 rounded-lg border border-line-subtle bg-surface-raised p-5";
  const title = <TextLink href={taskHref(task.id)} className="min-w-0 truncate no-underline hover:underline">{task.title}</TextLink>;
  if (closed) {
    return (
      <section data-testid="task-card" data-state="done" aria-label={task.title} className="flex items-center gap-3 rounded-lg border border-line-subtle bg-surface-raised px-5 py-3 text-md">
        <StepMark label={task.title} state="done" />
        {title}
        {task.completed ? <time dateTime={task.completed} className="ml-auto shrink-0 tabular-nums text-ink-muted">{at(task.completed)}</time> : null}
      </section>
    );
  }
  // Elsewhere it's one line, until something in it waits for the person.
  const here = task.chat === session || Boolean(task.ready || task.needs);
  if (task.started && !here) {
    return (
      <section data-testid="task-card" data-state="started" aria-label={task.title} className="flex items-center gap-3 rounded-lg border border-line-subtle bg-surface-raised px-5 py-3 text-md">
        <StepMark label={task.title} state="current" />
        {title}
        {next ? <span data-testid="task-next" className="ml-auto shrink-0 text-ink-muted">{next}</span> : null}
      </section>
    );
  }
  if (task.started) {
    return (
      <section data-testid="task-card" data-state="started" aria-label={task.title} className={frame}>
        <p className="flex text-lg font-medium text-ink-primary">{title}</p>
        <TaskSteps task={task} live={false} />
        <TaskFoot task={task} />
      </section>
    );
  }
  return (
    <ContextMenu items={[{ id: "remove", label: t("todo.menu.remove"), icon: "trash", danger: true, onSelect: () => remove.mutate(task.id, { ...failed, onSuccess: () => toast({ title: t("todo.said.removed"), action: { label: t("todo.undo"), run: () => restore.mutate(task.id, failed) } }) }) }]}>
      <section data-testid="task-card" data-state="set-up" aria-label={task.title} className={frame}>
        <div className="flex flex-col gap-1">
          <p className="text-lg font-medium text-ink-primary">{task.title}</p>
          <TaskGoal task={task} />
        </div>
        <FieldRows>
          <TaskFacts task={task} due={task.due ? <Field label={t("task.by")}>{() => <p className="flex min-h-control items-center text-md text-ink-primary">{dayWord(task.due as string, true)}</p>}</Field> : null} />
        </FieldRows>
        <TaskSteps task={task} live={false} />
        <TaskFoot task={task}><Button onClick={change}>{t("task.change")}</Button></TaskFoot>
      </section>
    </ContextMenu>
  );
}

/** The tasks set up in this chat or worked on in it, as cards under its messages. */
export function TaskCards({ session }: { session: string }) {
  const tasks = (useSetUpTasks(session).data?.tasks ?? []).filter(isSetUp);
  if (!tasks.length) return null;
  return <div className="flex flex-col gap-3">{tasks.map((task) => <TaskCard key={task.id} task={task} session={session} />)}</div>;
}
