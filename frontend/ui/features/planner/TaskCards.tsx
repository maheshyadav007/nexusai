"use client";

import type { Task } from "@/ui/client/contracts.generated";
import { desktopApi } from "@/ui/client/desktop";
import { useRunTime } from "@/ui/client/format";
import { isSetUp, useSetUpTasks } from "@/ui/client/tasks";
import { taskState } from "@/ui/client/workRows";
import { useAssistantIfAny } from "@/ui/features/assistant/AssistantProvider";
import { fullChatPath } from "@/ui/features/assistant/newChat";
import { Button } from "@/ui/primitives/Button";
import { chatCard } from "@/ui/primitives/ChatCard";
import { StateMark } from "@/ui/primitives/StateMark";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { Field, FieldRows } from "@/ui/primitives/Field";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";
import { TaskFacts, TaskFoot, TaskGoal, TaskSteps } from "./TaskParts";
import { taskHref, useTaskMenu } from "./useTaskMenu";
import { useDayWord } from "./words";
import { localNow } from "@/ui/client/todos";
import { useNow } from "@/ui/client/clock";

/** A task before it starts, as a card in the chat it was asked for in, and one worked on in that same
 *  chat, with its steps. One with a session of its own is lines there (SessionLines.tsx). */
function TaskCard({ task, session }: { task: Task; session: string }) {
  const assistant = useAssistantIfAny();
  const dayWord = useDayWord(localNow(useNow()).slice(0, 10));
  const at = useRunTime();
  const menu = useTaskMenu();
  const state = taskState(task);
  const over = state === "done" || state === "canceled";
  const own = task.chat === session;
  const change = () => {
    if (assistant) assistant.fill(session, t("task.change.prompt", { name: task.title }));
    else void desktopApi()?.quick?.("open-in-app", fullChatPath(session));
  };
  // Its own session is its chat: the steps are behind its header, and only what it needs stands here.
  if (own && task.set_up_in !== session) return over || (task.stage === "working" && !task.needs) ? null : <TaskFoot task={task} here bare />;
  const title = <TextLink href={taskHref(task.id)} className="min-w-0 truncate no-underline hover:underline">{task.title}</TextLink>;
  if (over) {
    return (
      <section data-testid="task-card" data-state="done" aria-label={task.title} className={chatCard("line")}>
        <StateMark state={state === "done" ? "done" : "stopped"} />
        {title}
        {task.completed ? <time dateTime={task.completed} className="ml-auto shrink-0 tabular-nums text-ink-muted">{at(task.completed)}</time> : null}
      </section>
    );
  }
  if (task.started) {
    return (
      <ContextMenu items={menu(task)}>
        <section data-testid="task-card" data-state="started" aria-label={task.title} className={chatCard()}>
          <p className="flex text-md font-medium text-ink-primary">{title}</p>
          <TaskSteps task={task} live={false} />
          <TaskFoot task={task} here />
        </section>
      </ContextMenu>
    );
  }
  return (
    <ContextMenu items={menu(task)}>
      <section data-testid="task-card" data-state="set-up" aria-label={task.title} className={chatCard()}>
        <div className="flex flex-col gap-1">
          <p className="text-md font-medium text-ink-primary">{task.title}</p>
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

/** The tasks set up in this chat or worked on in it. */
export const useChatTasks = (session: string): Task[] => (useSetUpTasks(session).data?.tasks ?? []).filter(isSetUp);

export function TaskCards({ tasks, session }: { tasks: readonly Task[] | undefined; session: string }) {
  if (!tasks?.length) return null;
  return <div className="flex flex-col gap-3">{tasks.map((task) => <TaskCard key={task.id} task={task} session={session} />)}</div>;
}

/** The task a chat was opened for, when it isn't the chat it was asked for in. */
export const useOwnTask = (session: string | null): Task | undefined => useChatTasks(session ?? "").find((task) => task.chat === session && task.set_up_in !== session);
