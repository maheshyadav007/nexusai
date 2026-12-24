"use client";

import { SortMailCard } from "./SortMailCard";
import Link from "next/link";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { useCategories, useDecideCategory } from "@/ui/client/mail";
import { useDeveloperOptions } from "@/ui/client/settings";
import type { ChannelMessage, TodayView as TodayData, ToolApproval } from "@/ui/client/contracts.generated";
import { useDateOnly, useDateTime, useShortDate, useTimeOnly } from "@/ui/client/format";
import { useMailStatus, useSetImportance, useSetStatus } from "@/ui/client/mail";
import { groupApprovals, useApprovals, useDecideApprovals, useSessions } from "@/ui/client/sessions";
import { useLeadName } from "@/ui/client/home";
import { useProfile } from "@/ui/client/onboarding";
import { useChannel, useCockpit, useMatterWork, useMattersBrief, useMatterList, useTodoPins, useDismissChannel, useMarkTodaySeen, useReactToBrief, useReminders, useRemoveReminder, useRemoveTask, useRespondChannel, useSaveReminder, useSaveTask, useTasks, useToday, useWaitingCount, useAgentName } from "@/ui/client/work";
import { AskAgent } from "@/ui/features/agent/AskAgent";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { ApprovalGroupCard, QuestionCard } from "@/ui/features/assistant/Cards";
import { Markdown } from "@/ui/features/assistant/Markdown";
import { MessageSources } from "@/ui/features/assistant/MessageSources";
import { useOpenSource } from "@/ui/features/sources/context";
import { fullHref, mailSource, type PreviewSource } from "@/ui/features/sources/kinds";
import { SourceChip } from "@/ui/features/sources/SourceChip";
import { Icon, type IconName } from "@/ui/icons";
import { AttentionCount } from "@/ui/primitives/AttentionCount";
import { Badge } from "@/ui/primitives/Badge";
import { DoneRow } from "@/ui/primitives/DoneGroup";
import { Button } from "@/ui/primitives/Button";
import { Checkbox } from "@/ui/primitives/Checkbox";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Menu, type MenuItem } from "@/ui/primitives/Menu";
import { Textarea } from "@/ui/primitives/Input";
import { Presence, Reveal, Rise } from "@/ui/primitives/Motion";
import { Popover } from "@/ui/primitives/Popover";
import { WaxSeal } from "@/ui/primitives/WaxSeal";
import { Page } from "@/ui/primitives/Page";
import { Panel } from "@/ui/primitives/Panel";
import { Pressable } from "@/ui/primitives/Pressable";
import { quickLook } from "@/ui/primitives/SourceRef";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn, type StringKey } from "@/ui/strings";
import { isoDay, useNow } from "@/ui/client/clock";
import { isLate, localNow, todosOf, todoView } from "@/ui/client/todos";
import { useOpenItem } from "@/ui/features/agent/routines/DaySections";
import type { DayItem } from "@/ui/features/agent/routines/dayView";
import { useDay } from "@/ui/features/agent/routines/useDay";
import { useRoutineActions } from "@/ui/features/agent/routines/useRoutineActions";
import { useTodoActions } from "@/ui/features/planner/useTodoActions";
import { FinishSetup } from "./FinishSetup";
import { NeedsYou } from "./letter/NeedsYou";
import { countOf, needsOf } from "./letter/needs";
import { ThroughTheDay } from "./letter/ThroughTheDay";
import { TwoDays } from "./letter/TwoDays";
import { useChangedMatters } from "./matters/BriefTab";
import { APPROVALS_HREF, matterHref, useTodayView, type TodayView } from "./matters/parts";
import { WeekTab } from "./matters/WeekTab";
import { Tabs } from "@/ui/primitives/Tabs";

const MAIL_AGENT = "mail-agent";

function AskRow({ message }: { message: ChannelMessage }) {
  const respond = useRespondChannel();
  const dismiss = useDismissChannel();
  const assistant = useAssistant();
  const sessions = useSessions("");
  const title = sessions.data?.sessions.find((row) => row.id === message.session)?.title;
  return (
    <div className="flex flex-col gap-1">
      <p className="flex items-center gap-2 text-sm text-ink-muted">
        {message.session ? (
          <Pressable onClick={() => assistant.openSession(message.session as string)} className="focus-ring min-w-0 truncate rounded-sm underline underline-offset-2 transition-colors duration-fast hover:text-ink-primary">
            {title ?? message.agent}
          </Pressable>
        ) : (
          message.agent
        )}
        {message.source_ref ? <SourceChip source={message.source_ref} /> : null}
      </p>
      <QuestionCard questions={message.questions?.length ? message.questions.map((item) => ({ question: item.question, header: item.header ?? "", options: item.options ?? [], details: item.details ?? [], multiple: item.multiple ?? false })) : [{ question: message.text, options: message.options, multiple: message.multiple ?? false }]} about={message.text} pending={respond.isPending || dismiss.isPending} error={respond.error?.message ?? dismiss.error?.message ?? null} onAnswer={(answer) => respond.mutate({ id: message.id, answer })} onSkip={() => dismiss.mutate(message.id)} />
    </div>
  );
}

/** One thing waiting on the person, however it came to be, so it can be done alone or in bulk. */
// Past this many of one kind, they fold into one row: twenty memory notes read as one decision.
const GROUP_AT = 3;
// How long Today has to be open before leaving it counts as having looked.
const SEEN_AFTER_MS = 1000;
// Up to this many suggestions show as they are; more fold into one line to open.
const SUGGESTIONS_SHOWN = 3;

/** Many proposals of one kind as one row: accept them all, or open the list to go one by one. */
function ProposalGroup({ testid, icon, title, accept, items, children }: { testid: string; icon: IconName; title: string; accept: string; items: readonly WaitingItem[]; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const acceptAll = async () => {
    setBusy(true);
    try {
      for (const item of items) if (item.doIt) await item.doIt();
    } finally {
      setBusy(false);
    }
  };
  return (
    <li data-testid={testid} className="flex flex-col gap-2">
      <div className="flex items-center gap-3">
        <Icon name={icon} className="h-4 w-4 shrink-0 text-ink-muted" />
        <span className="min-w-0 flex-1 text-md text-ink-primary">{title}</span>
        <Button variant="quiet" aria-expanded={open} onClick={() => setOpen(!open)}>{t(open ? "today.group.hide" : "today.group.review")}</Button>
        <Button loading={busy} onClick={() => void acceptAll()}>{accept}</Button>
      </div>
      {open ? <ul className="flex flex-col gap-3 border-l border-line-subtle pl-4">{children}</ul> : null}
    </li>
  );
}

interface WaitingItem {
  key: string;
  title: string;
  /** Left out when reading it first matters, or when only the person can answer. */
  doIt?: () => Promise<unknown>;
  decline: () => Promise<unknown>;
}

type Acting = "accept" | "decline" | null;

/** Blocks both buttons while it runs, shows the agents' sign on the one pressed, and says how it went. */
function useRowAction(item: Pick<WaitingItem, "doIt" | "decline">) {
  const [acting, setActing] = useState<Acting>(null);
  const [done, setDone] = useState(false);
  const [failed, setFailed] = useState<{ which: Exclude<Acting, null>; why: string } | null>(null);
  const run = async (which: Exclude<Acting, null>) => {
    const action = which === "accept" ? item.doIt : item.decline;
    if (!action) return;
    setActing(which);
    setFailed(null);
    try {
      await action();
      setDone(true);
    } catch (error) {
      setFailed({ which, why: error instanceof Error ? error.message : String(error) });
    } finally {
      setActing(null);
    }
  };
  return { acting, done, failed, run };
}

function ProposalRow({ icon, title, meta, why, source, item, accept = t("tasks.accept"), decline = t("memory.decline"), kicker, matter, selecting, selected, onToggle }: { icon: IconName; title: string; meta: string; why?: string | null | undefined; source?: PreviewSource | null | undefined; item: WaitingItem; accept?: string; decline?: string; kicker?: string; matter?: MatterOf | undefined; selecting: boolean; selected: boolean; onToggle: () => void }) {
  const { acting, done, failed, run } = useRowAction(item);
  const lead = useLeadName();
  const { go } = useTodayView();
  const busy = acting !== null || done;
  return (
    <Rise as="li" settle data-testid="proposal" data-state={done ? "done" : failed ? "failed" : acting ? "running" : "idle"} className="ai-edge flex flex-col gap-2 rounded-lg p-4">
      <div className="flex items-start gap-3">
        {selecting ? <div className="mt-1 shrink-0"><Checkbox label={t("today.select.item", { title })} hideLabel checked={selected} onChange={onToggle} /></div> : null}
        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-surface-sunken text-ink-secondary">
          <Icon name={icon} />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <p className="text-sm text-ink-secondary">{kicker ?? t("tasks.proposed", { name: lead })}</p>
          <p className="break-words text-md font-medium text-ink-primary">{title}</p>
          <p className="text-sm tabular-nums text-ink-muted">{meta}</p>
          {why ? <p className="text-sm text-ink-secondary">{why}</p> : null}
          {source ? <div><SourceChip source={source} /></div> : null}
          {/* Which matter it's for, so a suggestion is never an orphan line. */}
          {matter ? <Pressable data-testid="proposal-matter" onClick={() => go("matters", matter.id)} className="focus-ring self-start rounded-sm text-sm text-accent-default underline underline-offset-2 hover:text-accent-hover">{t("today.proposal.for", { title: matter.title })}</Pressable> : null}
        </div>
        {selecting ? null : (
          <div className="flex shrink-0 items-center gap-2">
            {done ? (
              <span role="status" className="flex items-center gap-1 text-sm text-status-success"><Icon name="check" className="h-4 w-4" />{t("today.action.doneLabel")}</span>
            ) : (
              <>
                <Button variant="quiet" thinking loading={acting === "decline"} disabled={busy} onClick={() => void run("decline")}>{decline}</Button>
                <Button variant="primary" thinking loading={acting === "accept"} disabled={busy} onClick={() => void run("accept")}>{accept}</Button>
              </>
            )}
          </div>
        )}
      </div>
      {failed ? (
        <p role="alert" className="flex flex-wrap items-center gap-2 text-sm text-status-danger">
          {t("today.action.failed", { why: failed.why })}
          <Button variant="quiet" size="inline" onClick={() => void run(failed.which)}>{t("today.action.again")}</Button>
        </p>
      ) : null}
    </Rise>
  );
}

/** Picks several at once. Runs them one by one, so a failure stays selected and can be tried again. */
function BulkBar({ items, picked, onPick, onClear, onCancel }: { items: readonly WaitingItem[]; picked: ReadonlySet<string>; onPick: (keys: readonly string[]) => void; onClear: () => void; onCancel: () => void }) {
  const toast = useToast();
  const [progress, setProgress] = useState<{ done: number; total: number; which: "accept" | "decline" } | null>(null);
  const chosen = items.filter((item) => picked.has(item.key));
  const doable = chosen.filter((item) => item.doIt);
  const run = async (which: "accept" | "decline") => {
    const list = which === "accept" ? doable : chosen;
    const failed: string[] = [];
    setProgress({ done: 0, total: list.length, which });
    for (const [index, item] of list.entries()) {
      try {
        await (which === "accept" ? item.doIt?.() : item.decline());
      } catch {
        failed.push(item.key);
      }
      setProgress({ done: index + 1, total: list.length, which });
    }
    setProgress(null);
    if (failed.length) {
      onPick(failed);
      toast({ title: t("today.select.partly", { done: list.length - failed.length, failed: failed.length }), tone: "danger" });
    } else {
      onCancel();
      toast({ title: t("today.select.done", { done: list.length }) });
    }
  };
  const busy = progress !== null;
  const counting = progress ? t("today.select.progress", { done: progress.done, total: progress.total }) : null;
  return (
    <div data-testid="bulk-bar" className="sticky top-0 z-raised flex flex-wrap items-center gap-2 rounded-lg bg-surface-sunken p-2">
      <span role="status" className="px-2 text-sm tabular-nums text-ink-secondary">{chosen.length ? t("today.select.count", { count: chosen.length }) : t("today.select.none")}</span>
      <Button variant="quiet" disabled={busy} onClick={() => onPick(chosen.length === items.length ? [] : items.map((item) => item.key))}>{t("today.select.all")}</Button>
      <span className="flex-1" />
      <Button variant="quiet" disabled={busy} onClick={() => { onClear(); onCancel(); }}>{t("today.select.cancel")}</Button>
      <Button thinking loading={progress?.which === "decline"} disabled={busy || !chosen.length} onClick={() => void run("decline")}>{progress?.which === "decline" ? counting : t("today.select.decline", { count: chosen.length })}</Button>
      <Button variant="primary" thinking loading={progress?.which === "accept"} disabled={busy || !doable.length} onClick={() => void run("accept")}>{progress?.which === "accept" ? counting : t("today.select.doIt", { count: doable.length })}</Button>
    </div>
  );
}

/** Everything agents are waiting on the person for, in one place, answered right here. The
 *  same panel opens from the shield in the top bar, so both always agree. */
type MatterOf = { id: number; title: string };

/** Which matter each task or reminder belongs to, from the matters' own lists of their work. */
function useMatterOf(): (key: string) => MatterOf | undefined {
  const open = useMatterList(false);
  const brief = useMattersBrief();
  const found = new Map<string, MatterOf>();
  for (const matter of [...(open.data?.matters ?? []), ...(brief.data?.suggested ?? [])]) {
    for (const work of matter.work ?? []) found.set(`${work.kind}:${work.id}`, { id: matter.id, title: matter.title });
  }
  return (key) => found.get(key);
}

/** Everything waiting for the person's yes that isn't inside a matter (2026-11-29): agents'
 *  questions and approvals first, then suggestions with no matter: to-dos, reminders and folders.
 *  A matter's own suggestions wait on the Matters page; memory suggestions aren't approvals
 *  (decision 22). Shown in the Approvals tab
 *  and the shield's panel, so both always agree. */
export function WaitingOnYou({ inPopover = false, bare = false }: { inPopover?: boolean; bare?: boolean } = {}) {
  const lead = useLeadName();
  const channel = useChannel();
  const approvals = useApprovals();
  const tasks = useTasks(false);
  const reminders = useReminders();
  const matterOf = useMatterOf();
  const saveTask = useSaveTask();
  const removeTask = useRemoveTask();
  const saveReminder = useSaveReminder();
  const removeReminder = useRemoveReminder();
  const decideApprovals = useDecideApprovals();
  const dismiss = useDismissChannel();
  const formatWhen = useDateTime();
  const formatDay = useDateOnly();
  const asks = (channel.data?.messages ?? []).filter((message) => message.kind === "ask");
  const pending = approvals.data?.approvals ?? [];
  const inMatter = useMatterWork();
  const loose = (kind: "task" | "reminder", id: number) => !inMatter.has(`${kind}:${id}`);
  const proposedTasks = (tasks.data?.tasks ?? []).filter((task) => task.proposed && loose("task", task.id));
  const proposedReminders = (reminders.data?.reminders ?? []).filter((reminder) => reminder.proposed && loose("reminder", reminder.id));
  // A later email shows these done. The person closes them, or keeps them open.
  const doneTasks = (tasks.data?.tasks ?? []).filter((task) => task.looks_done && !task.proposed && loose("task", task.id));
  const doneReminders = (reminders.data?.reminders ?? []).filter((reminder) => reminder.looks_done && !reminder.proposed && loose("reminder", reminder.id));
  // Folders the agents suggested, which have no matter of their own.
  const categories = useCategories();
  const decideCategory = useDecideCategory();
  const proposedFolders = (categories.data?.categories ?? []).filter((category) => category.proposed);
  const count = useWaitingCount();
  const [selecting, setSelecting] = useState(false);
  // What only an agent can't settle (approvals, questions) shows first. Suggestions can wait, so
  // past a few they fold into one line: twelve memories and four folders read as one decision.
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const groups = groupApprovals(pending);
  const groupKey = (group: readonly ToolApproval[]) => `approval-${group[0]?.session}-${group[0]?.tool}`;
  const taskItem = (task: (typeof proposedTasks)[number]): WaitingItem => ({ key: `task-${task.id}`, title: task.title, doIt: () => saveTask.mutateAsync({ id: task.id, title: task.title, notes: task.notes, status: task.status, due: task.due ?? null, thread: task.thread ?? null, proposed: false }), decline: () => removeTask.mutateAsync(task.id) });
  const reminderItem = (reminder: (typeof proposedReminders)[number]): WaitingItem => ({ key: `reminder-${reminder.id}`, title: reminder.title, doIt: () => saveReminder.mutateAsync({ id: reminder.id, title: reminder.title, when: reminder.when, repeat: reminder.repeat, thread: reminder.thread ?? null, task: reminder.task ?? null, proposed: false }), decline: () => removeReminder.mutateAsync(reminder.id) });
  const doneTaskItem = (task: (typeof doneTasks)[number]): WaitingItem => ({ key: `done-task-${task.id}`, title: task.title, doIt: () => saveTask.mutateAsync({ id: task.id, title: task.title, notes: task.notes, status: "done", due: task.due ?? null, thread: task.thread ?? null, proposed: false }), decline: () => saveTask.mutateAsync({ id: task.id, title: task.title, notes: task.notes, status: task.status, due: task.due ?? null, thread: task.thread ?? null, proposed: false }) });
  const doneReminderItem = (reminder: (typeof doneReminders)[number]): WaitingItem => ({ key: `done-reminder-${reminder.id}`, title: reminder.title, doIt: () => removeReminder.mutateAsync(reminder.id), decline: () => saveReminder.mutateAsync({ id: reminder.id, title: reminder.title, when: reminder.when, repeat: reminder.repeat, thread: reminder.thread ?? null, task: reminder.task ?? null, proposed: false }) });
  const approvalItem = (group: readonly ToolApproval[]): WaitingItem => {
    const ids = group.map((row) => row.id);
    // Mail going out and commands running are read one at a time, never waved through in a batch.
    const careful = group.some((row) => row.preview?.kind === "mail" || row.preview?.kind === "command");
    return { key: groupKey(group), title: group[0]?.tool_label ?? group[0]?.tool ?? "", ...(careful ? {} : { doIt: () => decideApprovals.mutateAsync({ allow: ids }) }), decline: () => decideApprovals.mutateAsync({ deny: ids }) };
  };
  const folderItem = (name: string): WaitingItem => ({ key: `folder-${name}`, title: name, doIt: () => decideCategory.mutateAsync({ name, accept: true }), decline: () => decideCategory.mutateAsync({ name, accept: false }) });
  const askItem = (message: ChannelMessage): WaitingItem => ({ key: `ask-${message.id}`, title: message.text, decline: () => dismiss.mutateAsync(message.id) });
  const suggestionCount = proposedTasks.length + proposedReminders.length + doneTasks.length + doneReminders.length + proposedFolders.length;
  const folded = !selecting && suggestionCount > SUGGESTIONS_SHOWN;
  const allItems: readonly WaitingItem[] = [
    ...groups.map(approvalItem),
    ...asks.map(askItem),
    ...proposedTasks.map(taskItem),
    ...proposedReminders.map(reminderItem),
    ...doneTasks.map(doneTaskItem),
    ...doneReminders.map(doneReminderItem),
    ...proposedFolders.map((folder) => folderItem(folder.name)),
  ];
  const toggle = (key: string) =>
    setPicked((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  const row = (item: WaitingItem) => ({ item, selecting, selected: picked.has(item.key), onToggle: () => toggle(item.key) });
  if (channel.isError) return <ErrorState title={t("channel.error")} onRetry={() => void channel.refetch()} />;
  // Nothing waiting is said once, by the page, not by an empty panel.
  if (!channel.isSuccess || count === 0) return null;
  return (
    <Panel {...(inPopover || bare ? { bare: true } : { id: "today-needs" })} headless={bare} icon="approvals" title={t(inPopover || bare ? "waiting.title" : "today.needsYou")} count={count} urgent={count > 0} {...(count && !inPopover && !bare ? { hint: t("today.needsYou.hint") } : {})} action={inPopover ? <TextLink className="text-sm" href={APPROVALS_HREF}>{t("waiting.openAll")}</TextLink> : allItems.length > 1 && !selecting ? <Button variant="quiet" size="inline" data-testid="bulk-select" onClick={() => setSelecting(true)}>{t("today.select")}</Button> : undefined}>
      {selecting ? (
        <>
          <BulkBar items={allItems} picked={picked} onPick={(keys) => setPicked(new Set(keys))} onClear={() => setPicked(new Set())} onCancel={() => { setSelecting(false); setPicked(new Set()); }} />
          {allItems.filter((item) => picked.has(item.key)).some((item) => !item.doIt) ? <p className="text-sm text-ink-muted">{t("today.select.review")}</p> : null}
        </>
      ) : null}
      <Presence>
        {groups.map((group) => {
          const item = approvalItem(group);
          // While picking, each approval is one line: its own ticks would look like part of the selection.
          if (selecting) {
            return (
              <ul key={item.key}>
                <ProposalRow {...row(item)} icon="approvals" title={tn("approvals.group", group.length, { label: item.title })} meta={group[0]?.session_title ?? ""} />
              </ul>
            );
          }
          return (
            <Rise key={item.key} settle className="flex flex-col gap-1">
              <p className="flex items-center gap-2 text-sm text-ink-muted">{group[0]?.session_title}</p>
              <ApprovalGroupCard approvals={group} />
            </Rise>
          );
        })}
        {asks.map((message) => {
          const item = askItem(message);
          return (
            <Rise key={item.key} settle data-testid="channel-message" className="flex items-start gap-2">
              {selecting ? <div className="mt-1 shrink-0"><Checkbox label={t("today.select.item", { title: item.title })} hideLabel checked={picked.has(item.key)} onChange={() => toggle(item.key)} /></div> : null}
              <div className="min-w-0 flex-1"><AskRow message={message} /></div>
            </Rise>
          );
        })}
      </Presence>
      {folded ? (
        <div data-testid="suggestions-fold" className="flex items-center gap-3 rounded-lg bg-surface-sunken p-3">
          <Icon name="thinking" className="h-4 w-4 shrink-0 text-ink-muted" />
          <span className="min-w-0 flex-1 text-md text-ink-primary">{tn("today.suggestions.count", suggestionCount, { name: lead })}</span>
          <Button variant="quiet" aria-expanded={showSuggestions} onClick={() => setShowSuggestions(!showSuggestions)}>{t(showSuggestions ? "today.group.hide" : "today.group.review")}</Button>
        </div>
      ) : null}
      {folded && !showSuggestions ? null : <ul className="flex flex-col gap-3">
        <Presence>
          {(() => {
            const rows = proposedTasks.map((task) => {
              const item = taskItem(task);
              return <ProposalRow key={item.key} {...row(item)} icon="tasks" title={task.title} source={task.source_ref} matter={matterOf(`task:${task.id}`)} meta={task.due ? t("today.proposal.taskDue", { when: formatDay(task.due) }) : t("today.proposal.task")} />;
            });
            if (selecting || rows.length <= GROUP_AT) return rows;
            return (
              <ProposalGroup key="task-group" testid="proposal-group-tasks" icon="tasks" title={t("today.group.tasks", { count: rows.length, name: lead })} accept={t("today.group.addAll")} items={proposedTasks.map(taskItem)}>
                {rows}
              </ProposalGroup>
            );
          })()}
          {proposedReminders.map((reminder) => {
            const item = reminderItem(reminder);
            return <ProposalRow key={item.key} {...row(item)} icon="reminders" title={reminder.title} source={reminder.source_ref} matter={matterOf(`reminder:${reminder.id}`)} meta={t("today.proposal.reminder", { when: formatWhen(reminder.when) })} />;
          })}
          {doneTasks.map((task) => {
            const item = doneTaskItem(task);
            return <ProposalRow key={item.key} {...row(item)} icon="check" kicker={t("today.looksDone")} title={task.title} source={task.source_ref} matter={matterOf(`task:${task.id}`)} meta={task.due ? t("today.proposal.taskDue", { when: formatDay(task.due) }) : t("today.proposal.task")} why={task.looks_done} accept={t("today.looksDone.close")} decline={t("today.looksDone.keep")} />;
          })}
          {doneReminders.map((reminder) => {
            const item = doneReminderItem(reminder);
            return <ProposalRow key={item.key} {...row(item)} icon="check" kicker={t("today.looksDone")} title={reminder.title} source={reminder.source_ref} matter={matterOf(`reminder:${reminder.id}`)} meta={t("today.proposal.reminder", { when: formatWhen(reminder.when) })} why={reminder.looks_done} accept={t("today.looksDone.close")} decline={t("today.looksDone.keep")} />;
          })}
          {proposedFolders.map((folder) => {
            const item = folderItem(folder.name);
            return <ProposalRow key={item.key} {...row(item)} icon="folder" title={folder.name} meta={t("today.proposal.folder")} why={folder.why} accept={t("today.proposal.folder.make")} />;
          })}
        </Presence>
      </ul>}
    </Panel>
  );
}

/** The calendar day a moment falls on, here: YYYY-MM-DD. */
const localDay = (moment: number) => isoDay(new Date(moment));

/** The letter's end: what got done since yesterday, who signed it, and, on hover, what it was
 *  written from and how the next one gets better. */
function LetterEnd({ data }: { data: TodayData }) {
  const react = useReactToBrief();
  const toast = useToast();
  const lead = useLeadName();
  const day = useShortDate();
  const [open, setOpen] = useState(false);
  const [telling, setTelling] = useState(false);
  const said = data.prep_comment ?? "";
  const [comment, setComment] = useState(said);
  useEffect(() => setComment(said), [said]);
  const done = data.prep_done ?? [];
  const session = data.prep_session;
  // What they write is an instruction for the next brief, saved at once (IL-23).
  const send = () => {
    if (!session) return;
    react.mutate({ session, artifact: data.prep_artifact ?? undefined, comment: comment.trim() }, { onSuccess: () => { toast({ title: t("today.brief.saved") }); setTelling(false); }, onError: () => toast({ title: t("today.brief.failed"), tone: "danger" }) });
  };
  return (
    <footer className="group/end flex flex-col gap-2">
      <div className="font-letter flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
        {done.length ? (
          <p data-testid="brief-done" className="text-lg">
            {tn("today.brief.ps", done.length)}{" "}
            <Pressable aria-expanded={open} onClick={() => setOpen(!open)} className="rounded-sm underline decoration-line-strong underline-offset-4 hover:decoration-ink-primary">{open ? t("today.brief.ps.hide") : t("today.brief.ps.see")}</Pressable>
          </p>
        ) : null}
        {lead ? <p className="letter-flourish ml-auto text-title">{t("today.brief.sign", { agent: lead })}</p> : null}
      </div>
      <Reveal open={open}>
        <ul aria-label={t("today.brief.done")} data-testid="brief-done-list" className="flex flex-col">
          {done.map((item, index) => <DoneRow key={`${item.title}-${index}`} title={item.title} meta={[item.when ? day(item.when) : null, item.why || null].filter(Boolean).join(" · ")} />)}
        </ul>
      </Reveal>
      {session ? (
        <div data-testid="brief-feedback" className={`flex flex-col gap-2 transition-opacity duration-fast focus-within:opacity-100 group-hover/end:opacity-100 ${telling ? "" : "opacity-0"}`}>
          <div className="flex flex-wrap items-center gap-1">
            {data.prep_sources?.length ? <MessageSources sources={data.prep_sources} quiet /> : null}
            <Button variant="quiet" aria-expanded={telling} data-testid="brief-tell" onClick={() => setTelling(!telling)}>{t("today.brief.tell", { agent: lead })}</Button>
          </div>
          {telling ? (
            <form className="flex flex-col gap-2" onSubmit={(event) => { event.preventDefault(); send(); }}>
              <Textarea data-testid="brief-comment" aria-label={t("today.brief.tell", { agent: lead })} rows={2} value={comment} onChange={(event) => setComment(event.target.value)} />
              <div><Button type="submit" thinking loading={react.isPending} disabled={!comment.trim() || comment.trim() === said}>{t("today.brief.send")}</Button></div>
            </form>
          ) : said ? <p data-testid="brief-said" className="text-sm text-ink-secondary">{said}</p> : null}
        </div>
      ) : null}
    </footer>
  );
}

/** Today stays about the person's day: the app speaks here only when something of its own
 *  stopped working and needs them, with the way to fix it. Everything else is in the Cockpit. */
function ProblemLine() {
  const cockpit = useCockpit();
  const problems = (cockpit.data?.health ?? []).filter((item) => item.state === "problem");
  if (!problems.length) return null;
  return (
    <div className="flex flex-col gap-2">
      {problems.map((item) => (
        <p key={item.id} role="alert" data-testid="today-problem" className="flex flex-wrap items-center gap-3 rounded-lg border border-status-danger/30 bg-status-danger/10 px-4 py-3 text-md text-status-danger">
          <Icon name="error" className="h-4 w-4 shrink-0" />
          <span className="min-w-0 flex-1">{t("today.problem", { what: item.label, detail: item.detail })}</span>
          <Link href={item.link ?? "/backoffice?section=overview"} className="focus-ring rounded-sm font-medium text-status-danger underline underline-offset-2">{t("today.problem.fix")}</Link>
        </p>
      ))}
    </div>
  );
}

function useGreeting(): string {
  const profile = useProfile();
  const name = profile.data?.name?.trim().split(" ")[0];
  const hour = new Date().getHours();
  const part = hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening";
  return name ? t(`today.greeting.${part}.named` as StringKey, { name }) : t(`today.greeting.${part}` as StringKey);
}

const NUMBERS = t("today.needs.numbers").split(",");
const NO_ROWS: never[] = [];

/** How many things need the person, in words up to nine: counted by the app, so it never says again
 *  what the first line says. */
function countWords(count: number, any: boolean): string {
  if (!count) return t(any ? "today.needs.allDone" : "today.needs.none");
  return tn("today.needs.count", count, { number: NUMBERS[count - 1] ?? count.toLocaleString() });
}

/** Today, as a letter the person can finish (2026-12-24): what needs them, their day beside the
 *  agent's, the small repeats, and the P.S. Nothing on it moves until they do something. */
export function TodayScreen() {
  const today = useToday();
  const mail = useMailStatus();
  const greeting = useGreeting();
  const lead = useLeadName();
  const date = useDateOnly();
  const time = useTimeOnly();
  const { mutate: markSeen } = useMarkTodaySeen();
  // Marked on leaving, so what came in stays marked while the person is reading it. A visit of
  // under a second isn't a look: React's development mode leaves and comes back at once.
  useEffect(() => {
    const opened = Date.now();
    return () => {
      if (Date.now() - opened >= SEEN_AFTER_MS) markSeen();
    };
  }, [markSeen]);
  const { view: shown, matter: linked, go } = useTodayView();
  const developer = useDeveloperOptions();
  const router = useRouter();
  // Matters have their own page now; an old address to one goes there.
  useEffect(() => {
    if (shown === "matters") router.replace(matterHref(linked));
  }, [shown, linked, router]);

  const moment = useNow();
  const now = localNow(moment);
  const dayNow = localDay(moment);
  const list = useMatterList(false);
  const tasks = useTasks(true);
  const reminders = useReminders(true);
  const pins = useTodoPins();
  const day = useDay(moment);
  const openPrep = () => router.push("/agent/schedules");
  const openRoutine = useOpenItem(openPrep);
  const { items: workItems, dialogs } = useRoutineActions();
  const routineItems = (item: DayItem) => workItems(item.of);
  const todoActions = useTodoActions({ now, pins: pins.data?.pins ?? NO_ROWS, onOpen: () => router.push("/planner") });
  const todos = useMemo(() => todoView(todosOf(tasks.data?.tasks ?? [], reminders.data?.reminders ?? [], dayNow), now), [tasks.data, reminders.data, dayNow, now]);

  const data = today.data;
  const matters = list.data?.matters ?? NO_ROWS;
  const sections = data?.prep_session ? data.prep_sections : null;
  const needs = needsOf({ sections, matters, stopped: day.view.needs, todos: todos.today, now });
  const count = countOf(needs, matters);
  const ready = Boolean(data && list.data && tasks.data && reminders.data);
  const noMail = mail.data?.state === "off" && !data?.needs_you.length && !data?.waiting.length;
  const sealedAt = data?.prep_updated ?? data?.prep_at;
  const letter = (
    <div data-testid="today-prep" className="flex flex-col gap-6">
      {data?.prep_freshness && data.prep_freshness !== "fresh" && data.prep_freshness !== "none" ? <p role="status" className="text-center text-sm text-ink-secondary">{t(`today.brief.freshness.${data.prep_freshness}`)}</p> : null}
      {today.isError ? <ErrorState title={t("today.error")} onRetry={() => void today.refetch()} /> : null}
      {today.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {data && noMail ? <EmptyState icon="today" title={t("today.empty.title")} description={t("today.empty.description")} action={<TextLink href="/connectors?connector=email">{t("mail.noAccount.action")}</TextLink>} /> : null}
      {/* A brief from before briefs had lines is shown as it was written. */}
      {data?.prep_text && data.prep_session && !sections ? <div className="font-letter"><Markdown text={data.prep_text} sources={data.prep_sources ?? []} size="lead" /></div> : null}
      {ready ? <NeedsYou needs={needs} sources={data?.prep_sources ?? []} routineItems={routineItems} onOpenRoutine={openRoutine} todos={todoActions} /> : null}
      {ready ? <TwoDays agent={lead ?? ""} today={dayNow} coming={todos.today.filter((todo) => todo.time !== null && !isLate(todo, now))} finished={todos.done} next={todos.next} todos={todoActions} view={day.view} nextRoutine={day.nextToday} routineItems={routineItems} onOpenRoutine={openRoutine} /> : null}
      <ThroughTheDay today={dayNow} />
      {data ? <LetterEnd data={data} /> : null}
    </div>
  );
  return (
    <Page label={t("nav.today")}>
      <div className="mx-auto flex w-full max-w-reading flex-col gap-6">
        {/* The seal keeps its corner; the greeting is centred between two of its widths, so they never touch. */}
        <header className="relative flex min-h-seal flex-col items-center justify-center gap-1 px-seal text-center max-sm:px-header">
          <h1 className="font-serif text-display text-ink-primary">{greeting}</h1>
          {ready && !noMail ? <p data-testid="today-count" className="font-letter text-lg text-ink-secondary">{countWords(count, needs.length > 0)}</p> : null}
          {lead ? <div className="absolute right-0 top-0"><WaxSeal from={t("today.brief.stamp", { agent: lead })} day={date(dayNow)} time={sealedAt ? time(sealedAt) : ""} note={sealedAt ? t("today.brief.seal.updated") : ""} /></div> : null}
        </header>
        <ProblemLine />
        {/* Until it's sorted the AI reads nothing, so this comes before everything else. */}
        <SortMailCard />
        {/* Setup comes right after the greeting, never scrolled away under the brief (2026-12-06). */}
        <FinishSetup />
        {/* Week is kept for developer options while its use is judged (2026-11-29). */}
        {developer ? (
          <Tabs
            label={t("matters.tabs")}
            value={shown === "week" ? "week" : "brief"}
            onValueChange={(next) => go(next as TodayView)}
            tabs={[{ value: "brief", label: t("matters.tab.brief"), content: letter }, { value: "week", label: t("matters.tab.week"), content: <WeekTab /> }]}
          />
        ) : letter}
        {dialogs}
      </div>
    </Page>
  );
}
