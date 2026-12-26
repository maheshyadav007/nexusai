"use client";

import type { ReactNode } from "react";
import { taskState, workState } from "@/ui/client/workRows";
import { PlanSteps } from "@/ui/features/agent/PlanSteps";
import { useOwnTask } from "@/ui/features/planner/TaskCards";
import { TaskSteps } from "@/ui/features/planner/TaskParts";
import { useTaskMenu } from "@/ui/features/planner/useTaskMenu";
import { Icon } from "@/ui/icons";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { StateMark } from "@/ui/primitives/StateMark";
import { t } from "@/ui/strings";
import { ConversationSwitcher } from "./ConversationSwitcher";
import { MARK, useAgentCard, useChatTask, useOpenChat, useWaitingChats, useWorkMenu } from "./Work";

/** What a session an agent started is for, whoever does it: where it is, its title, how many of its
 *  steps are done, and the way back to the chat it came from. Pressed, it shows the steps. Any other
 *  chat has the switcher. */
export function SessionHeader({ session, full = false }: { session: string | null; full?: boolean }) {
  const work = useChatTask(session)?.task;
  const task = useOwnTask(session);
  const cardOf = useAgentCard();
  const waiting = useWaitingChats()(session);
  const open = useOpenChat(full);
  const workMenu = useWorkMenu(work);
  const taskMenu = useTaskMenu();
  if (!work && !task) return <ConversationSwitcher full={full} {...(full ? { session } : {})} />;
  const title = work ? work.objective : task!.title;
  const state = work ? workState(work, waiting) : taskState(task!);
  const steps = (work ? work.plan : task!.steps) ?? [];
  const done = steps.filter((step) => step.state === "done").length;
  const up = work ? (work.assigner === "person" ? null : work.assigner_session) : task!.set_up_in;
  const agent = work ? cardOf(work.owner)?.name : null;
  const look = "flex h-control min-w-0 items-center gap-2 rounded-md px-2 text-md";
  const line: ReactNode = (
    <>
      <StateMark state={MARK[state]} />
      <span data-testid="chat-title" className="min-w-0 truncate font-medium text-ink-primary" title={title}>{title}</span>
      {steps.length ? <span data-testid="session-count" className="shrink-0 tabular-nums text-ink-muted">{done}/{steps.length}</span> : null}
      {agent ? <span data-testid="chat-agent" className="shrink-0 text-sm text-ink-muted">{agent}</span> : null}
    </>
  );
  return (
    <div data-testid="work-header" className="flex min-w-0 items-center gap-1">
      {up && open ? (
        <Pressable data-testid="work-back" aria-label={work ? t("work.back", { place: cardOf(work.assigner)?.name ?? "" }) : t("task.back")} onClick={() => open(up)} className="focus-ring flex h-control w-control shrink-0 items-center justify-center rounded-md text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary">
          <Icon name="chevronLeft" className="h-4 w-4" />
        </Pressable>
      ) : null}
      {workMenu.dialog}
      <ContextMenu items={work ? workMenu.items : taskMenu(task!)}>
        <div className="flex min-w-0">
          {steps.length ? (
            <Popover label={t("work.steps", { title })} align="start" size="menu" trigger={<Pressable data-testid="session-steps" className={`focus-ring ${look} transition-colors duration-fast hover:bg-hover data-[state=open]:bg-selected`}>{line}</Pressable>}>
              <div className="max-h-popover-fit overflow-y-auto p-5">{work ? <PlanSteps plan={work.plan ?? []} working={state === "working"} /> : <TaskSteps task={task!} live={false} bare />}</div>
            </Popover>
          ) : <div className={look}>{line}</div>}
        </div>
      </ContextMenu>
    </div>
  );
}
