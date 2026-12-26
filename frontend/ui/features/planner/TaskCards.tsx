"use client";

import type { Task } from "@/ui/client/contracts.generated";
import { desktopApi } from "@/ui/client/desktop";
import { useRunTime } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { isSetUp, useSetUpTasks } from "@/ui/client/tasks";
import { taskState } from "@/ui/client/workRows";
import { useAssistantIfAny } from "@/ui/features/assistant/AssistantProvider";
import { fullChatPath } from "@/ui/features/assistant/newChat";
import { AgentFace, Curve, useOpenChat } from "@/ui/features/assistant/Work";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { chatCard } from "@/ui/primitives/ChatCard";
import { StepMark } from "@/ui/primitives/Checkbox";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { Field, FieldRows } from "@/ui/primitives/Field";
import { Pressable } from "@/ui/primitives/Pressable";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";
import { TaskFacts, TaskFoot, TaskGoal, TaskResult, TaskSteps, useNext } from "./TaskParts";
import { taskHref, useTaskMenu } from "./useTaskMenu";
import { useDayWord } from "./words";
import { localNow } from "@/ui/client/todos";
import { useNow } from "@/ui/client/clock";

/** A task in the chat it was asked for in, or the one it's worked on in. Before Start and while it
 *  needs the person it's a card; otherwise, where it was asked for, one line like agents' work: a
 *  click goes into its chat, and that chat's arrow comes back. */
function TaskCard({ task, session, full }: { task: Task; session: string; full: boolean }) {
  const assistant = useAssistantIfAny();
  const dayWord = useDayWord(localNow(useNow()).slice(0, 10));
  const at = useRunTime();
  const next = useNext(task);
  const menu = useTaskMenu();
  const open = useOpenChat(full);
  const state = taskState(task);
  const over = state === "done" || state === "canceled";
  const own = task.chat === session;
  const change = () => {
    if (assistant) assistant.fill(session, t("task.change.prompt", { name: task.title }));
    else void desktopApi()?.quick?.("open-in-app", fullChatPath(session));
  };
  const chat = own ? null : task.chat;
  const title = <TextLink href={taskHref(task.id)} className="min-w-0 truncate no-underline hover:underline">{task.title}</TextLink>;
  if (own && over) {
    return (
      <section data-testid="task-card" data-state="done" aria-label={task.title} className={chatCard("line")}>
        <StepMark label={task.title} state="done" />
        {title}
        {task.completed ? <time dateTime={task.completed} className="ml-auto shrink-0 tabular-nums text-ink-muted">{at(task.completed)}</time> : null}
      </section>
    );
  }
  if (over || (!own && state !== "asks")) {
    const line = (
      <>
        <Curve up={over} />
        <span className={`min-w-0 truncate text-md ${over ? "text-ink-secondary" : "text-ink-primary"}`}>{task.title}</span>
        <span data-testid="task-next" className="flex shrink-0 items-center gap-1 text-sm text-ink-muted">{state === "canceled" ? t("work.state.canceled") : over ? <>{task.completed ? at(task.completed) : null}<Icon name="check" className="h-3 w-3" /><span className="sr-only">{t("work.finished")}</span></> : next}</span>
      </>
    );
    const row = "flex w-full items-center gap-2 rounded-md py-1 pl-1 text-left";
    return (
      <section data-testid="task-card" data-state={over ? "done" : "started"} aria-label={task.title} className="-mt-1 flex flex-col gap-1">
        <ContextMenu items={menu(task)}>
          {chat && open ? <Pressable onClick={() => open(chat)} className={`focus-ring ${row} transition-colors duration-fast hover:bg-hover`}>{line}</Pressable> : <div className={row}>{line}</div>}
        </ContextMenu>
        {over ? <TaskResult task={task} /> : null}
      </section>
    );
  }
  if (task.started) {
    return (
      <ContextMenu items={menu(task)}>
        <section data-testid="task-card" data-state="started" aria-label={task.title} className={chatCard()}>
          <p className="flex text-md font-medium text-ink-primary">{title}</p>
          {/* In its own chat it was just said. */}
          {task.needs && !own ? <TaskResult task={task} /> : null}
          <TaskSteps task={task} live={false} />
          <TaskFoot task={task} {...(chat && open ? { onOpen: () => open(chat) } : {})} here={own} />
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

export function TaskCards({ tasks, session, full }: { tasks: readonly Task[] | undefined; session: string; full: boolean }) {
  if (!tasks?.length) return null;
  return <div className="flex flex-col gap-3">{tasks.map((task) => <TaskCard key={task.id} task={task} session={session} full={full} />)}</div>;
}

/** The task a chat was opened for, when it isn't the chat it was asked for in. */
export const useOwnTask = (session: string | null): Task | undefined => useChatTasks(session ?? "").find((task) => task.chat === session && task.set_up_in !== session);

/** What a task's own chat is for, with the way back to where it was asked for, like WorkHeader. */
export function TaskHeader({ task, full = false }: { task: Task; full?: boolean }) {
  const lead = useLeadName();
  const open = useOpenChat(full);
  const menu = useTaskMenu();
  const up = task.set_up_in;
  return (
    <div data-testid="work-header" className="flex min-w-0 items-center gap-2">
      {up && open ? (
        <Pressable data-testid="work-back" aria-label={t("task.back")} onClick={() => open(up)} className="focus-ring flex h-control w-control shrink-0 items-center justify-center rounded-md text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary">
          <Icon name="chevronLeft" className="h-4 w-4" />
        </Pressable>
      ) : null}
      <ContextMenu items={menu(task)}>
        <div className="flex min-w-0 items-center gap-2 rounded-md py-1 pr-2 text-md">
          <AgentFace id="session" />
          <span data-testid="chat-agent" className="shrink-0 font-medium text-ink-primary">{lead}</span>
          <span data-testid="chat-title" className="min-w-0 truncate text-ink-muted" title={task.title}>{task.title}</span>
        </div>
      </ContextMenu>
    </div>
  );
}
