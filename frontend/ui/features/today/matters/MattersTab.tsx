"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { query } from "@/ui/client/api";
import type { MatterChange, MatterDetail, MatterRow, MatterWork } from "@/ui/client/contracts.generated";
import { useDateOnly, useShortDate, useTimeOnly } from "@/ui/client/format";
import { useMatter, useMatterList, useMattersBrief, usePrefetchMatter, useWaitingCount, useMergeMatter, useReminders, useRemoveReminder, useRemoveTask, useSaveReminder, useSaveTask, useTasks, useUnlinkThread, useUnmergeMatter } from "@/ui/client/work";
import { useLeadName } from "@/ui/client/home";
import { useHideFromAi } from "@/ui/features/mail/HideFromAi";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import Link from "next/link";
import { AskAgent } from "@/ui/features/agent/AskAgent";
import { fullHref, mailSource } from "@/ui/features/sources/kinds";
import { QUIET_DAYS, useChangedMatters } from "./BriefTab";
import { SourceChip } from "@/ui/features/sources/SourceChip";
import { useOpenSource } from "@/ui/features/sources/context";
import { Icon } from "@/ui/icons";
import { Avatar } from "@/ui/primitives/Avatar";
import { Button } from "@/ui/primitives/Button";
import { RoundCheck } from "@/ui/primitives/Checkbox";
import { DoneGroup, DoneRow } from "@/ui/primitives/DoneGroup";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Pressable, RowButton } from "@/ui/primitives/Pressable";
import { Tabs } from "@/ui/primitives/Tabs";
import { IconButton } from "@/ui/primitives/IconButton";
import { Page } from "@/ui/primitives/Page";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { WaitingOnYou } from "@/ui/features/today/TodayScreen";
import { Select } from "@/ui/primitives/Select";
import { StateMark } from "@/ui/primitives/StateMark";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { useToast } from "@/ui/primitives/Toast";
import { MarkGlyph } from "@/ui/primitives/Track";
import { t, tn, type StringKey } from "@/ui/strings";
import { useMatterActions, useTimelineActions } from "./matterActions";
import { DecisionBar, DoneBar, SuggestedFoot } from "./DecisionBar";
import { MARK } from "@/ui/features/assistant/Work";
import { taskHref, useFinishTask, useTaskMenu } from "@/ui/features/planner/useTaskMenu";
import { taskState } from "@/ui/client/workRows";
import { typing } from "@/ui/features/assistant/Shortcuts";
import { KIND_MARK, MATTERS_SHOW, StateText, countsOf, kindLabel, useDue, useMattersView, useTodayView, type MattersShow, type MattersTabName } from "./parts";

/** A matter waiting on someone else this long is due a nudge, as on the brief. */
const chasing = (matter: MatterRow) => matter.state === "waiting_on_others" && (matter.quiet_days ?? 0) >= QUIET_DAYS;

function ListItem({ matter, selected, onlySuggested, changed, onPick }: { matter: MatterRow; selected: boolean; onlySuggested: boolean; changed: boolean; onPick: () => void }) {
  const due = useDue();
  const day = useShortDate();
  const lead = useLeadName();
  const actions = useMatterActions(matter);
  const when = matter.due ? due(matter.due) : null;
  // The lead's undecided suggestions mark the matter where it is; they never move it.
  const suggests = matter.state !== "done" && (onlySuggested || (matter.work?.some((item) => item.proposed) ?? false));
  // The row has room for its state and what's worth a look; how much mail it is only when nothing is.
  const marked = changed || suggests || chasing(matter);
  return (
    <ContextMenu items={actions}>
    <div data-testid="matter-list-item">
      <RowButton aria-current={selected ? "true" : undefined} onClick={onPick} className={`flex-col items-stretch gap-1 ${selected ? "bg-selected hover:bg-selected" : ""}`}>
        <span className="flex items-baseline justify-between gap-2">
          <span className={`truncate text-md ${selected ? "font-medium text-ink-primary" : "text-ink-primary"}`}>{matter.title}</span>
          {when ? <span className={`shrink-0 text-sm tabular-nums ${when.overdue ? "text-status-danger" : "text-status-warning"}`}>{when.text}</span> : null}
        </span>
        <span className="flex min-w-0 items-center gap-2 overflow-hidden whitespace-nowrap text-sm text-ink-muted">
          <StateText state={matter.state} />
          {marked ? null : <span aria-hidden>·</span>}
          <span className={marked ? "sr-only" : "min-w-0 truncate"}>{matter.state === "done" && matter.last_date ? `${day(matter.last_date)} · ${countsOf(matter)}` : countsOf(matter)}</span>
          {changed ? (
            <>
              <span aria-hidden>·</span>
              <span data-testid="matter-changed" className="shrink-0 font-medium text-accent-default">{t("matters.changed.short")}</span>
            </>
          ) : null}
          {chasing(matter) ? (
            <>
              <span aria-hidden>·</span>
              <span data-testid="matter-chase" className="shrink-0 text-status-warning">{t("matters.mark.followUp")}</span>
            </>
          ) : null}
          {suggests ? (
            <>
              <span aria-hidden>·</span>
              <span data-testid="matter-suggests" className="min-w-0 truncate text-accent-default">{t(onlySuggested ? "matters.mark.onlySuggested" : "matters.mark.suggests", { name: lead })}</span>
            </>
          ) : null}
        </span>
      </RowButton>
    </div>
    </ContextMenu>
  );
}

/** `onLast` runs after the matter's last suggestion is accepted or declined: nothing is left to
 * decide there, so the next matter rolls in, as after Done or Dismiss (2026-11-29). */
function WorkItem({ item, onLast, draft }: { item: MatterWork; onLast?: (() => void) | undefined; draft?: ReactNode }) {
  const due = useDue();
  const tasks = useTasks(false);
  const save = useSaveTask();
  const finishTask = useFinishTask();
  const taskMenu = useTaskMenu();
  const remove = useRemoveTask();
  const reminders = useReminders();
  const saveReminder = useSaveReminder();
  const removeReminder = useRemoveReminder();
  const when = item.when ? due(item.when) : null;
  const meta = [t(`matters.work.${item.kind}` as StringKey), when?.text].filter(Boolean).join(" · ");
  // Suggested by the AI: kept or turned down right here, each on its own (2026-12-14).
  if (item.proposed && (item.kind === "task" || item.kind === "reminder")) {
    const task = item.kind === "task" ? tasks.data?.tasks.find((row) => row.id === item.id) : undefined;
    const reminder = item.kind === "reminder" ? reminders.data?.reminders.find((row) => row.id === item.id) : undefined;
    const busy = save.isPending || remove.isPending || saveReminder.isPending || removeReminder.isPending;
    const keep = () => {
      if (task) save.mutate({ id: task.id, title: task.title, notes: task.notes, status: task.status, due: task.due ?? null, thread: task.thread ?? null, proposed: false }, { onSuccess: () => onLast?.() });
      if (reminder) saveReminder.mutate({ id: reminder.id, title: reminder.title, when: reminder.when, repeat: reminder.repeat, thread: reminder.thread ?? null, task: reminder.task ?? null, proposed: false, every_minutes: reminder.every_minutes ?? null, days: reminder.days ?? null, window_start: reminder.window_start ?? null, window_end: reminder.window_end ?? null, until: reminder.until ?? null }, { onSuccess: () => onLast?.() });
    };
    const decline = () => {
      if (task) remove.mutate(task.id, { onSuccess: () => onLast?.() });
      if (reminder) removeReminder.mutate(reminder.id, { onSuccess: () => onLast?.() });
    };
    return (
      <li data-testid="matter-suggested" className="flex items-center justify-between gap-3">
        <span className="flex min-w-0 flex-col">
          <span className="text-md text-ink-primary">{item.title}</span>
          <span className={`text-sm tabular-nums ${when?.overdue ? "text-status-danger" : "text-ink-muted"}`}>{meta}</span>
        </span>
        <span className="flex shrink-0 items-center gap-1">
          {draft}
          <Button disabled={(!task && !reminder) || busy} onClick={keep}>{t("matters.keep")}</Button>
          <IconButton icon="close" label={t("matters.decline")} disabled={(!task && !reminder) || busy} onClick={decline} />
        </span>
      </li>
    );
  }
  if (item.kind === "task") {
    const task = tasks.data?.tasks.find((row) => row.id === item.id);
    return (
      <li className="flex items-start justify-between gap-3">
        <span className="flex min-w-0 flex-col gap-1">
          {/* Its words open it. Only the circle ticks it off, and one an agent is doing has none. */}
          <ContextMenu items={task ? taskMenu(task) : []}>
            <span className="flex min-w-0 items-start gap-2">
              {task && task.done_by === "posty" ? <span className="mt-px flex"><StateMark state={MARK[taskState(task)]} /></span> : <RoundCheck label={t("todo.check", { title: item.title })} checked={false} onChange={() => task && finishTask(task)} />}
              <Link href={taskHref(item.id)} className="focus-ring min-w-0 rounded-sm text-md text-ink-primary hover:underline">{item.title}</Link>
            </span>
          </ContextMenu>
          <span className={`pl-5 text-sm tabular-nums ${when?.overdue ? "text-status-danger" : "text-ink-muted"}`}>{meta}</span>
        </span>
        {draft ? <span className="shrink-0">{draft}</span> : null}
      </li>
    );
  }
  return (
    <li className="flex items-start gap-2">
      <Icon name={item.kind === "reminder" ? "reminders" : "date"} className="mt-px h-4 w-4 shrink-0 text-ink-muted" />
      <span className="flex min-w-0 flex-col gap-1">
        <span className="text-md text-ink-primary">{item.title}</span>
        <span className={`text-sm tabular-nums ${when?.overdue ? "text-status-danger" : "text-ink-muted"}`}>{meta}</span>
      </span>
    </li>
  );
}

function WorkList({ work, onNext, draft }: { work: readonly MatterWork[]; onNext: () => void; draft?: ReactNode }) {
  // Only the last suggestion waiting moves on; with others left, the matter stays open.
  const onLast = work.filter((item) => item.proposed).length === 1 ? onNext : undefined;
  const ids = new Set(work.filter((item) => item.kind === "task").map((item) => item.id));
  // A reminder that belongs to a to-do is listed under it: it finishes and moves with it.
  const top = work.filter((item) => !(item.kind === "reminder" && item.parent != null && ids.has(item.parent)));
  // Draft sits on the first to-do: in a matter waiting on the person, that's the reply (2026-12-14).
  const replyTask = top.find((item) => item.kind === "task");
  return (
    <ul className="flex flex-col divide-y divide-line-subtle">
      {top.map((item) => {
        const under = item.kind === "task" ? work.filter((child) => child.kind === "reminder" && child.parent === item.id) : [];
        return (
          <li key={`${item.kind}-${item.id}`} className="flex flex-col gap-2 px-3 py-2">
            <ul className="flex flex-col"><WorkItem item={item} onLast={item.proposed ? onLast : undefined} {...(draft && item === replyTask ? { draft } : {})} /></ul>
            {under.length ? (
              <ul aria-label={t("matters.work.under")} className="ml-5 flex flex-col gap-2 border-l border-line-subtle pl-3">
                {under.map((child) => <WorkItem key={`reminder-${child.id}`} item={child} onLast={child.proposed ? onLast : undefined} />)}
              </ul>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

/** Everything that happened, top to bottom as it happened, in the matter's own scroll. It starts
 *  with the latest page of changes; "Load earlier" brings earlier ones, up to the start. */
/** One change on the timeline, with its own menu: open its email, go to the start, take its
 *  conversation out of the matter, or off the AI. */
function Entry({ event, toStart, children }: { event: MatterChange; toStart: () => void; children: ReactNode }) {
  return <ContextMenu items={useTimelineActions(event, { toStart })}>{children}</ContextMenu>;
}

/** Who moved and what they did, as a sentence: "Priya wrote", "You replied", "Posty linked a
 *  conversation"; anything else is its kind and what it was about. */
function Said({ event, lead }: { event: MatterChange; lead: string }) {
  const who = (name: string, verb: string) => <span><span className="font-medium text-ink-primary">{name}</span> <span className="text-ink-secondary">{verb}</span></span>;
  if ((event.kind === "started" || event.kind === "mail") && event.who) return who(event.who, t("matters.wrote"));
  if (event.kind === "sent") return who(t("matters.you"), t("matters.replied"));
  if (event.kind === "joined") return who(lead, t("matters.linkedThread"));
  return (
    <span className="min-w-0 truncate">
      <span className="font-medium text-ink-primary">{kindLabel(event.kind)}</span> <span className="text-ink-secondary">{event.text}</span>
    </span>
  );
}

function Timeline({ detail, startRef }: { detail: MatterDetail; startRef: { current: (() => void) | null } }) {
  const dateOnly = useDateOnly();
  const time = useTimeOnly();
  const lead = useLeadName();
  const preview = useOpenSource();
  // Each day once, above its changes: "Today", or the date.
  const dayOf = (when: string) => {
    const date = new Date(when);
    if (date.toDateString() === new Date().toDateString()) return t("matters.timeline.today");
    return dateOnly(`${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`);
  };
  const box = useRef<HTMLOListElement>(null);
  const [earlier, setEarlier] = useState<MatterChange[]>([]);
  const [more, setMore] = useState(detail.earlier);
  const [loading, setLoading] = useState(false);
  const events = [...earlier, ...detail.events];
  // A new matter starts at its newest change.
  useEffect(() => {
    setEarlier([]);
    setMore(detail.earlier);
  }, [detail.matter.id]);
  // Everything up to where it started, then the top of it in view.
  const toStart = async () => {
    let oldest = events[0];
    let older = more;
    const found: MatterChange[] = [];
    setLoading(true);
    try {
      while (older && oldest) {
        const page = await query("matters.events", { id: detail.matter.id, before: oldest.id });
        found.unshift(...page.events);
        oldest = page.events[0];
        older = page.earlier;
      }
      setEarlier((shown) => [...found, ...shown]);
      setMore(false);
    } finally {
      setLoading(false);
    }
    requestAnimationFrame(() => box.current?.scrollIntoView({ block: "start", behavior: "smooth" }));
  };
  startRef.current = () => void toStart();
  const loadEarlier = async () => {
    const oldest = events[0];
    if (!more || loading || !oldest) return;
    setLoading(true);
    try {
      const page = await query("matters.events", { id: detail.matter.id, before: oldest.id });
      setEarlier((shown) => [...page.events, ...shown]);
      setMore(page.earlier);
    } finally {
      setLoading(false);
    }
  };
  return (
    <section aria-label={t("matters.timeline")} className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-ink-secondary">{t("matters.timeline")}</h3>
      <ol
        ref={box}
        data-testid="matter-timeline"
        tabIndex={0}
        aria-busy={loading}
        // Home goes to where it started, as the menus' "Go to the start" does.
        onKeyDown={(event) => { if (event.key === "Home") { event.preventDefault(); void toStart(); } }}
        // Part of the matter's one scroll (2026-11-29); earlier changes come with the button.
        className="flex flex-col"
      >
        {more ? (
          <li className="pb-2 text-sm text-ink-muted">
            <Button variant="quiet" size="inline" className="-ml-2" loading={loading} onClick={() => void loadEarlier()}>{t("matters.timeline.loading")}</Button>
          </li>
        ) : null}
        {events.map((event, index) => {
          const day = new Date(event.time).toDateString();
          const newDay = index === 0 || new Date(events[index - 1]!.time).toDateString() !== day;
          return (
            <Entry key={event.id} event={event} toStart={() => void toStart()}>
            <li data-testid="timeline-entry" className="grid grid-cols-timeline gap-3">
              {/* One rail through every change (2026-12-14): the day in the margin on its first
                  change, a mark by who moved (ring them, dot you, diamond an agent), a sentence,
                  and what the email said or the conversation that was linked. */}
              <span className={`text-sm tabular-nums ${newDay ? "text-ink-muted" : "invisible"}`}>{dayOf(event.time)}</span>
              <span aria-hidden className="relative flex justify-center">
                <span className={`absolute w-px bg-line-subtle ${index === 0 ? "top-2" : "top-0"} ${index === events.length - 1 ? "h-2" : "bottom-0"}`} />
                <span className="relative mt-1"><MarkGlyph {...KIND_MARK[event.kind]} /></span>
              </span>
              <div className="flex min-w-0 gap-3 pb-4">
                <div className="flex min-w-0 flex-1 flex-col gap-1 text-md">
                  <Said event={event} lead={lead} />
                  {event.excerpt && event.source && (event.kind === "started" || event.kind === "mail" || event.kind === "sent") ? (
                    // What the email said opens it, as its chip did.
                    <Pressable data-testid="timeline-email" onClick={(click) => (click.metaKey || click.ctrlKey ? preview.openFull(event.source!) : preview.open(event.source!))} className="rounded-sm text-left">
                      <q className="line-clamp-2 font-serif text-lg italic text-ink-primary decoration-line-strong underline-offset-4 hover:underline">{event.excerpt}</q>
                    </Pressable>
                  ) : null}
                  {event.kind === "joined" && event.source ? <span className="min-w-0"><SourceChip source={event.source} look="link" /></span> : null}
                  {event.why && (event.kind === "joined" || event.kind === "moved" || event.kind === "linked") ? <span className="text-sm text-ink-muted">{event.why}</span> : null}
                </div>
                <span className="shrink-0 text-sm tabular-nums text-ink-faint">{time(event.time)}</span>
              </div>
            </li>
            </Entry>
          );
        })}
      </ol>
    </section>
  );
}

/** One matter, top to bottom in the order it's needed: what to do next, what's open, what
 * happened. What it's alike, its files, and why its conversations are together come last. */
function Detail({ detail, position, onNext }: { detail: MatterDetail; position: string; onNext: () => void }) {
  const matter = detail.matter;
  const short = useShortDate();
  const unlink = useUnlinkThread();
  const merge = useMergeMatter();
  const unmerge = useUnmergeMatter();
  const { go } = useTodayView();
  const toast = useToast();
  const [together, setTogether] = useState(false);
  const hide = useHideFromAi();
  const openSource = useOpenSource();
  // The timeline knows how to go to its start; the header's menu asks it to.
  const startRef = useRef<(() => void) | null>(null);
  const actions = useMatterActions(matter, { open: false, toStart: () => startRef.current?.() });
  const done = matter.state === "done";
  const thread = matter.latest ? Number(matter.latest.ref) : null;
  const people = detail.people.slice(0, 3);
  // What was on its card on Today: a reply to write, or a nudge when it's gone quiet.
  const draft = thread && !done && matter.state === "waiting_on_you" ? <Link href={`${fullHref(mailSource(thread))}?draft`} data-testid="matter-draft" className="focus-ring press ai-glow relative inline-flex h-control shrink-0 items-center rounded-md px-3 text-md font-medium text-ink-primary">{t("matters.draft")}</Link> : null;
  const nudge = thread && !done && chasing(matter) ? <AskAgent context={[`mail:${thread}`]} title={t("today.chase.title")} label={t("today.chase.draft")} text={t("today.chase.ask")} /> : null;
  return (
    <article className="flex min-h-0 min-w-0 flex-1 flex-col">
      {/* Its own scroll: reading a long matter never moves the list beside it. */}
      <div data-testid="matter-body" className="category-scroll flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto overscroll-contain px-6 py-5">
      <div className="flex max-w-reading flex-col gap-5">
      <ContextMenu items={[...actions, { id: "together", label: tn("matters.together.fold", detail.threads.length), divider: true, onSelect: () => setTogether(true) }]}>
      {/* The title, then one line about it (2026-12-14): who it waits on, who's in it, since when,
          how much; what can be done to it is on right-click. */}
      <header data-testid="matter-header" tabIndex={0} className="focus-ring -mx-3 -my-2 flex flex-col gap-2 rounded-lg px-3 py-2 transition-colors duration-fast hover:bg-hover data-[state=open]:bg-hover">
        <h2 className="line-clamp-2 font-serif text-title text-ink-primary">{matter.title}</h2>
        <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-muted">
          <StateText state={matter.state} />
          {people.length ? <><span aria-hidden>·</span><span className="min-w-0 truncate">{[...people, ...(detail.people.length > people.length ? [t("matters.people.more", { count: detail.people.length - people.length })] : [])].join(", ")}</span></> : null}
          <span aria-hidden>·</span>
          <span className="tabular-nums">{countsOf(matter)}</span>
          {matter.started ? <><span aria-hidden>·</span><span className="tabular-nums">{t("matters.started", { when: short(matter.started) })}</span></> : null}
        </div>
      </header>
      </ContextMenu>
      {matter.work?.length || detail.done?.length || draft || nudge ? (
        <section aria-label={t("matters.work")} className="flex flex-col gap-2">
          <h3 className="text-sm font-medium text-ink-secondary">{t("matters.work")}</h3>
          {/* Every kind in one block: to-dos, reminders, dates, and the reply or nudge it needs. */}
          <div className="flex flex-col overflow-hidden rounded-lg border border-line-subtle bg-surface-raised">
            {matter.work?.some((item) => item.kind === "task") ? null : draft || nudge ? (
              <div className="flex items-center justify-between gap-3 border-b border-line-subtle px-3 py-2 last:border-b-0">
                <span className="text-md text-ink-primary">{t(draft ? "matters.reply" : "matters.nudge")}</span>
                {draft ?? nudge}
              </div>
            ) : null}
            {matter.work?.length ? <WorkList work={matter.work} onNext={onNext} {...(draft ? { draft } : {})} /> : null}
            {detail.done?.length ? (
              <div className="border-t border-line-subtle px-3 py-2">
                <DoneGroup label={t("done.label")} count={detail.done.length} testid="matter-work-done">
                  {detail.done.map((item) => <DoneRow key={`${item.kind}-${item.id}`} testid="work-done" title={item.title} meta={[t(`matters.work.${item.kind}` as StringKey), item.when ? short(item.when) : null].filter(Boolean).join(" · ")} />)}
                </DoneGroup>
              </div>
            ) : null}
            {done ? null : <SuggestedFoot matter={matter} onNext={onNext} />}
          </div>
        </section>
      ) : null}
      <Timeline detail={detail} startRef={startRef} />
      {(detail.related ?? []).length ? (
        <section aria-label={t("matters.related")} className="flex flex-col gap-2">
          <h3 className="text-sm font-medium text-ink-secondary">{t("matters.related")}</h3>
          <p className="text-sm text-ink-muted">{t("matters.related.hint")}</p>
          <ul className="flex flex-col gap-3">
            {(detail.related ?? []).map((other) => (
              <ContextMenu key={other.matter} items={[
                { id: "open", label: t("menu.open"), onSelect: () => go("matters", other.matter) },
                { id: "merge", label: t("matters.related.merge"), onSelect: () => merge.mutate({ id: other.matter, into: matter.id }, {
                  onSuccess: () => toast({ title: t("matters.related.merged"), action: { label: t("matters.unmerge"), run: () => unmerge.mutate(other.matter) } }),
                  onError: (error) => toast({ title: error.message, tone: "danger" }),
                }) },
              ]}>
              <li data-testid="related-matter" className="flex flex-wrap items-center justify-between gap-2">
                <span className="flex min-w-0 flex-col gap-1">
                  <Pressable onClick={() => go("matters", other.matter)} className="truncate rounded-sm text-left text-md text-ink-primary transition-colors duration-fast hover:text-accent-default">{other.title}</Pressable>
                  <span className="text-sm text-ink-muted">{[t(`matters.state.${other.state}` as StringKey), other.why].filter(Boolean).join(" · ")}</span>
                </span>
              </li>
              </ContextMenu>
            ))}
          </ul>
        </section>
      ) : null}
      {(detail.files ?? []).length ? (
        <section aria-label={t("matters.files")} className="flex flex-col gap-2">
          <h3 className="text-sm font-medium text-ink-secondary">{t("matters.files")}</h3>
          <ul className="flex flex-col gap-2">
            {(detail.files ?? []).map((file) => (
              <li key={file.ref} className="flex min-w-0 flex-wrap items-center gap-2 text-md text-ink-primary">
                <Icon name="attachment" className="h-4 w-4 shrink-0 text-ink-muted" />
                <span className="min-w-0 truncate">{file.title}</span>
                {file.source ? <SourceChip source={file.source} /> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {together ? (
      <section aria-label={t("matters.together")} className="flex flex-col gap-3 border-t border-line-subtle pt-4">
        <header className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-medium text-ink-secondary">{tn("matters.together.fold", detail.threads.length)}</h3>
          <IconButton icon="close" size="inline" label={t("matters.together.close")} onClick={() => setTogether(false)} />
        </header>
        {(
          <ul className="flex flex-col gap-3">
            {detail.threads.map((thread) => (
              <ContextMenu key={thread.id} items={[
                { id: "open", label: t("matters.menu.openEmail"), onSelect: () => openSource.open({ ...mailSource(thread.id), title: thread.subject }) },
                ...(detail.threads.length > 1 && thread.how !== "start" ? [{ id: "unlink", label: t("matters.menu.notPart"), divider: true, onSelect: () => unlink.mutate(thread.id, { onSuccess: () => toast({ title: t("matters.notPart.done") }) }) }] : []),
                { id: "hide", label: t("menu.hideFromAi"), icon: "keptFromAi" as const, onSelect: () => hide(thread.id) },
              ]}>
              <li data-testid="matter-conversation" className="flex flex-col gap-1">
                <SourceChip source={{ ...mailSource(thread.id), title: thread.subject, date: thread.last_date }} />
                <p className="text-sm text-ink-secondary">{thread.how === "start" ? t("matters.together.start") : thread.why}</p>
              </li>
              </ContextMenu>
            ))}
          </ul>
        )}
      </section>
      ) : null}
      </div>
      </div>
      {done ? <DoneBar matter={matter} position={position} /> : <DecisionBar matter={matter} position={position} onNext={onNext} />}
    </article>
  );
}

// Open matters by who moves next: the person first, then others, then what's only worth knowing.
const GROUP_ORDER: Record<MatterRow["state"], number> = { waiting_on_you: 0, waiting_on_others: 1, fyi: 2, done: 3 };
const SHOWS: Record<Exclude<MattersShow, "open" | "done">, MatterRow["state"]> = { you: "waiting_on_you", others: "waiting_on_others", fyi: "fyi" };

/** The Matters page (2026-11-29): two tabs. Matters, each with its own suggestions; and
 * Approvals, everything else waiting for a yes: agents' questions, actions they ask to take, and
 * suggestions that aren't in a matter. Today's counts open either one. */
export function MattersScreen() {
  const { tab, setTab } = useMattersView();
  const waiting = useWaitingCount();
  // A workspace: the one header row, then the list and the matter side by side to the bottom.
  return (
    <Page workspace label={t("nav.matters")}>
      <Tabs
        fill
        label={t("matters.tabs.label")}
        value={tab}
        onValueChange={(next) => setTab(next as MattersTabName)}
        bar={{ lead: t("nav.matters") }}
        tabs={[
          { value: "matters", label: t("matters.tab.list"), content: <MattersList /> },
          { value: "approvals", label: waiting ? t("matters.tab.approvals.count", { count: waiting }) : t("matters.tab.approvals"), content: <ApprovalsList count={waiting} /> },
        ]}
      />
    </Page>
  );
}

function ApprovalsList({ count }: { count: number }) {
  return <div className="quiet-scroll min-h-0 flex-1 overflow-y-auto px-6 py-4"><div className="max-w-reading">{count ? <WaitingOnYou bare /> : <EmptyState done icon="approvals" title={t("approvals.empty.title")} description={t("approvals.empty.description")} />}</div></div>;
}

/** The matters: one list picked from a menu, all open by default, and the
 * matter beside it. The list is a wheel: scrolling it opens each matter in turn. A matter with
 * a suggestion from the lead stays in its group, marked, so it's never missed. */
function MattersList() {
  const list = useMatterList(true);
  const brief = useMattersBrief();
  const { matter: chosen, show: asked, open: openMatter, choose } = useMattersView();
  const everything = list.data?.matters ?? [];
  const open = everything.filter((row) => row.state !== "done").sort((a, b) => GROUP_ORDER[a.state] - GROUP_ORDER[b.state]);
  const done = everything.filter((row) => row.state === "done");
  // A link to a done matter opens the Done list on it.
  const show: MattersShow = asked === "open" && done.some((row) => row.id === chosen) ? "done" : asked;
  const rows = show === "open" ? open : show === "done" ? done : open.filter((row) => row.state === SHOWS[show]);
  const onlySuggested = new Set((brief.data?.suggested ?? []).map((row) => row.id));
  const changed = useChangedMatters();
  const id = rows.some((row) => row.id === chosen) ? chosen : rows[0]?.id ?? null;
  const detail = useMatter(id);
  // While the next matter loads, the last one stays rather than flashing empty.
  const last = useRef(detail.data);
  if (detail.data) last.current = detail.data;
  const shown = detail.data ?? (id !== null && last.current && rows.some((row) => row.id === last.current?.matter.id) ? last.current : undefined);
  const prefetch = usePrefetchMatter();
  const at = rows.findIndex((row) => row.id === id);
  useEffect(() => {
    for (const near of [rows[at - 1], rows[at + 1]]) if (near) prefetch(near.id);
  }, [at, rows, prefetch]);
  const step = (by: number) => {
    const next = rows[Math.min(Math.max(at + by, 0), rows.length - 1)];
    if (next && next.id !== id) openMatter(next.id);
  };
  // After a decision: the next one, or from the last, the one before it, so a matter just closed
  // never stays open on the page.
  const onward = () => openMatter((rows[at + 1] ?? rows[at - 1])?.id ?? null);
  const move = useRef(step);
  move.current = step;
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey || typing(event.target)) return;
      // A list, menu or timeline that has the focus moves itself.
      if (event.target instanceof HTMLElement && event.target.closest("[role=listbox],[role=menu],[data-testid=matter-timeline]")) return;
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
      event.preventDefault();
      move.current(event.key === "ArrowDown" ? 1 : -1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  // The open matter's row stays in view as ↑↓ move through the list.
  const listBox = useRef<HTMLUListElement>(null);
  useEffect(() => {
    listBox.current?.querySelector("[aria-current=true]")?.scrollIntoView({ block: "nearest" });
  }, [id]);
  // Each group that has matters, and always the one showing; an empty one isn't offered.
  const counts: Record<MattersShow, number> = {
    open: open.length,
    you: open.filter((row) => row.state === "waiting_on_you").length,
    others: open.filter((row) => row.state === "waiting_on_others").length,
    fyi: open.filter((row) => row.state === "fyi").length,
    done: done.length,
  };
  const options = MATTERS_SHOW.filter((key) => key === "open" || key === show || counts[key] > 0).map((key) => ({ value: key, label: t(`matters.show.${key}` as StringKey, { count: counts[key] }) }));
  if (list.isError) return <ErrorState title={t("matters.error")} onRetry={() => void list.refetch()} />;
  return (
      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        {/* The list starts at the top and scrolls on its own; ↑↓ move through it (2026-12-14). */}
        <aside aria-label={t("matters.list.label")} className="flex min-h-0 shrink-0 flex-col gap-2 border-line-subtle p-2 md:w-matters-list md:border-r">
          <div className="px-1 pt-1">
            <Select quiet label={t("matters.list.which")} value={show} options={options} onChange={(next) => choose(next as MattersShow)} />
          </div>
          {list.isPending ? <Skeleton className="h-6 w-full" /> : null}
          {list.isSuccess && !rows.length ? <p className="p-3 text-md text-ink-muted">{t(show === "done" ? "matters.done.empty" : "matters.group.empty")}</p> : null}
          <ul ref={listBox} aria-label={t("matters.list.label")} data-testid={show === "done" ? "matters-done" : "matter-list"} className="quiet-scroll flex min-h-0 flex-1 flex-col gap-px overflow-y-auto">
            {rows.map((row) => <li key={row.id}><ListItem matter={row} selected={row.id === id} onlySuggested={onlySuggested.has(row.id)} changed={changed.has(row.id)} onPick={() => openMatter(row.id)} /></li>)}
          </ul>
        </aside>
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
          {id === null ? <div className="m-auto px-6"><EmptyState icon="tasks" title={t("matters.pick")} /></div> : null}
          {!shown && detail.isPending && id !== null ? <Skeleton className="h-7 w-full" /> : null}
          {detail.isError ? <ErrorState title={t("matters.notFound")} onRetry={() => void detail.refetch()} /> : null}
          {shown && id !== null ? <Detail detail={shown} position={t("matters.position", { at: Math.max(at, 0) + 1, count: rows.length })} onNext={onward} /> : null}
        </div>
      </div>
  );
}
