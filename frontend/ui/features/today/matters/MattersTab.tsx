"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { query } from "@/ui/client/api";
import type { MatterChange, MatterDetail, MatterRow, MatterWork } from "@/ui/client/contracts.generated";
import { useDateOnly, useShortDate, useTimeOnly } from "@/ui/client/format";
import { useMatter, useMatterList, useMattersBrief, usePrefetchMatter, useWaitingCount, useMergeMatter, useRemoveTask, useSaveTask, useTasks, useUnlinkThread, useUnmergeMatter } from "@/ui/client/work";
import { useLeadName } from "@/ui/client/home";
import { useHideFromAi } from "@/ui/features/mail/HideFromAi";
import { useOpenSource } from "@/ui/features/sources/context";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import Link from "next/link";
import { AskAgent } from "@/ui/features/agent/AskAgent";
import { fullHref, mailSource } from "@/ui/features/sources/kinds";
import { QUIET_DAYS, useChangedMatters } from "./BriefTab";
import { SourceChip } from "@/ui/features/sources/SourceChip";
import { Icon } from "@/ui/icons";
import { Avatar } from "@/ui/primitives/Avatar";
import { Button } from "@/ui/primitives/Button";
import { Checkbox, SuggestedCheck } from "@/ui/primitives/Checkbox";
import { DoneGroup, DoneRow } from "@/ui/primitives/DoneGroup";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Pressable, RowButton } from "@/ui/primitives/Pressable";
import { Tabs } from "@/ui/primitives/Tabs";
import { WaitingOnYou } from "@/ui/features/today/TodayScreen";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Wheel } from "@/ui/primitives/Wheel";
import { useToast } from "@/ui/primitives/Toast";
import { MarkGlyph } from "@/ui/primitives/Track";
import { t, tn, type StringKey } from "@/ui/strings";
import { useMatterActions, useTimelineActions } from "./matterActions";
import { DecisionBar, DoneBar } from "./DecisionBar";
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
  return (
    <ContextMenu items={actions}>
    <div data-testid="matter-list-item">
      <RowButton aria-current={selected ? "true" : undefined} onClick={onPick} className="flex-col items-stretch gap-1 py-3 hover:bg-transparent">
        <span className="flex items-baseline justify-between gap-2">
          <span className={`truncate text-md ${selected ? "font-medium text-ink-primary" : "text-ink-primary"}`}>{matter.title}</span>
          {when ? <span className={`shrink-0 text-sm tabular-nums ${when.overdue ? "text-status-danger" : "text-status-warning"}`}>{when.text}</span> : null}
        </span>
        <span className="flex items-center gap-2 text-sm text-ink-muted">
          <StateText state={matter.state} />
          <span aria-hidden>·</span>
          <span className="truncate">{matter.state === "done" && matter.last_date ? `${day(matter.last_date)} · ${countsOf(matter)}` : countsOf(matter)}</span>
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
          {/* The lead's undecided suggestions mark the matter where it is; they never move it. */}
          {matter.state !== "done" && (onlySuggested || matter.work?.some((item) => item.proposed)) ? (
            <>
              <span aria-hidden>·</span>
              <span data-testid="matter-suggests" className="shrink-0 text-accent-default">{t(onlySuggested ? "matters.mark.onlySuggested" : "matters.mark.suggests", { name: lead })}</span>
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
function WorkItem({ item, onLast }: { item: MatterWork; onLast?: (() => void) | undefined }) {
  const due = useDue();
  const lead = useLeadName();
  const tasks = useTasks(false);
  const save = useSaveTask();
  const remove = useRemoveTask();
  const when = item.when ? due(item.when) : null;
  const meta = [t(`matters.work.${item.kind}` as StringKey), when?.text].filter(Boolean).join(" · ");
  // Suggested by the AI: the same edge as everywhere, accepted or declined right here.
  if (item.kind === "task" && item.proposed) {
    const task = tasks.data?.tasks.find((row) => row.id === item.id);
    return (
      <li data-testid="matter-suggested" className="ai-edge flex flex-wrap items-center justify-between gap-3 rounded-md p-3">
        <span className="flex min-w-0 items-start gap-2">
          <span className="pt-px"><SuggestedCheck label={t("tasks.suggested.check")} /></span>
          <span className="flex min-w-0 flex-col gap-1">
            <span className="text-md text-ink-secondary">{item.title}</span>
            <span className="text-sm text-ink-muted">{[t("tasks.proposed", { name: lead }), when?.text].filter(Boolean).join(" · ")}</span>
          </span>
        </span>
        <span className="flex shrink-0 items-center gap-1">
          <Button variant="quiet" className="py-px" disabled={!task || remove.isPending} onClick={() => remove.mutate(item.id, { onSuccess: () => onLast?.() })}>{t("memory.decline")}</Button>
          <Button variant="primary" className="py-px" disabled={!task || save.isPending} onClick={() => task && save.mutate({ id: task.id, title: task.title, notes: task.notes, status: task.status, due: task.due ?? null, thread: task.thread ?? null, proposed: false }, { onSuccess: () => onLast?.() })}>{t("tasks.accept")}</Button>
        </span>
      </li>
    );
  }
  if (item.kind === "task") {
    const task = tasks.data?.tasks.find((row) => row.id === item.id);
    return (
      <li className="flex flex-col gap-1">
        <Checkbox label={item.title} checked={false} disabled={!task || save.isPending} onChange={() => task && save.mutate({ id: task.id, title: task.title, notes: task.notes, status: "done", due: task.due ?? null, thread: task.thread ?? null, proposed: false })} />
        <span className={`pl-5 text-sm tabular-nums ${when?.overdue ? "text-status-danger" : "text-ink-muted"}`}>{meta}{item.proposed ? ` · ${t("matters.work.suggested")}` : ""}</span>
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

function WorkList({ work, onNext }: { work: readonly MatterWork[]; onNext: () => void }) {
  // Only the last suggestion waiting moves on; with others left, the matter stays open.
  const onLast = work.filter((item) => item.proposed).length === 1 ? onNext : undefined;
  const ids = new Set(work.filter((item) => item.kind === "task").map((item) => item.id));
  // A reminder that belongs to a to-do is listed under it: it finishes and moves with it.
  const top = work.filter((item) => !(item.kind === "reminder" && item.parent != null && ids.has(item.parent)));
  return (
    <ul className="flex flex-col gap-3">
      {top.map((item) => {
        const under = item.kind === "task" ? work.filter((child) => child.kind === "reminder" && child.parent === item.id) : [];
        return (
          <li key={`${item.kind}-${item.id}`} className="flex flex-col gap-2">
            <ul className="flex flex-col"><WorkItem item={item} onLast={item.proposed ? onLast : undefined} /></ul>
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

/** Everything that happened, top to bottom as it happened, in its own scrolling box. It opens at
 *  the newest; scrolling up loads earlier changes until the start. */
/** One change on the timeline, with its own menu: open its email, go to the start, take its
 *  conversation out of the matter, or off the AI. */
function Entry({ event, toStart, children }: { event: MatterChange; toStart: () => void; children: ReactNode }) {
  return <ContextMenu items={useTimelineActions(event, { toStart })}>{children}</ContextMenu>;
}

function Timeline({ detail, startRef }: { detail: MatterDetail; startRef: { current: (() => void) | null } }) {
  const dateOnly = useDateOnly();
  const time = useTimeOnly();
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
  const kept = useRef<number | null>(null);
  const events = [...earlier, ...detail.events];
  // A new matter starts at its newest change.
  useEffect(() => {
    setEarlier([]);
    setMore(detail.earlier);
  }, [detail.matter.id]);
  useLayoutEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [detail.matter.id]);
  // Earlier changes go above without moving what's being read.
  useLayoutEffect(() => {
    if (box.current && kept.current !== null) {
      box.current.scrollTop = box.current.scrollHeight - kept.current;
      kept.current = null;
    }
  }, [earlier.length]);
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
    requestAnimationFrame(() => box.current?.scrollTo({ top: 0, behavior: "smooth" }));
  };
  startRef.current = () => void toStart();
  const loadEarlier = async () => {
    const oldest = events[0];
    if (!more || loading || !oldest) return;
    setLoading(true);
    try {
      const page = await query("matters.events", { id: detail.matter.id, before: oldest.id });
      kept.current = box.current ? box.current.scrollHeight - box.current.scrollTop : null;
      setEarlier((shown) => [...page.events, ...shown]);
      setMore(page.earlier);
    } finally {
      setLoading(false);
    }
  };
  return (
    <section aria-label={t("matters.timeline")} className="flex flex-col gap-3 border-t border-line-subtle pt-4">
      <header className="flex items-baseline justify-between gap-2">
        <h3 className="text-md font-medium text-ink-primary">{t("matters.timeline")}</h3>
        <span className="text-sm text-ink-muted">{t("matters.timeline.newest")}</span>
      </header>
      <ol
        ref={box}
        data-testid="matter-timeline"
        tabIndex={0}
        aria-busy={loading}
        // Home goes to where it started, as the menus' "Go to the start" does.
        onKeyDown={(event) => { if (event.key === "Home") { event.preventDefault(); void toStart(); } }}
        onScroll={(event) => {
          if (event.currentTarget.scrollTop < 48) void loadEarlier();
        }}
        className="category-scroll flex max-h-timeline flex-col overflow-y-auto overscroll-contain pr-2"
      >
        <li className="pb-3 text-sm text-ink-muted">
          {more ? <Button variant="quiet" className="-ml-3 py-px" loading={loading} onClick={() => void loadEarlier()}>{t("matters.timeline.loading")}</Button> : t("matters.timeline.start")}
        </li>
        {events.map((event, index) => {
          const day = new Date(event.time).toDateString();
          const newDay = index === 0 || new Date(events[index - 1]!.time).toDateString() !== day;
          return (
            <Entry key={event.id} event={event} toStart={() => void toStart()}>
            <li data-testid="timeline-entry" className="flex flex-col">
              {newDay ? <p className="pb-2 pt-1 text-sm font-medium tabular-nums text-ink-secondary">{dayOf(event.time)}</p> : null}
              <div className="grid grid-cols-timeline gap-3">
                <span className="pt-px text-sm tabular-nums text-ink-muted">{time(event.time)}</span>
                <span aria-hidden className="flex flex-col items-center">
                  <span className="pt-1"><MarkGlyph {...KIND_MARK[event.kind]} /></span>
                  {index < events.length - 1 ? <span className="w-px flex-1 bg-line-subtle" /> : null}
                </span>
                <div className="flex min-w-0 flex-col gap-1 pb-4">
                  <p className="text-md text-ink-primary"><span className="font-medium">{kindLabel(event.kind)}</span><span className="text-ink-secondary"> · {event.text}</span></p>
                  {/* Why matters where a conversation joined or left; elsewhere the line says it. */}
                  {event.why && (event.kind === "joined" || event.kind === "moved" || event.kind === "linked") ? <p className="text-sm text-ink-muted">{t("matters.why", { why: event.why })}</p> : null}
                  {event.source ? <div><SourceChip source={event.source} /></div> : null}
                </div>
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
  const due = useDue();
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
  const when = matter.due ? due(matter.due) : null;
  const done = matter.state === "done";
  const thread = matter.latest ? Number(matter.latest.ref) : null;
  const people = detail.people.slice(0, 3);
  return (
    <article className="flex min-h-0 min-w-0 flex-1 flex-col rounded-lg bg-surface-sunken">
      {/* Its own scroll: reading a long matter never moves the list beside it. */}
      <div data-testid="matter-body" className="category-scroll flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto overscroll-contain p-5">
      <div className="flex max-w-reading flex-col gap-5">
      <ContextMenu items={actions}>
      <header data-testid="matter-header" className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          <StateText state={matter.state} />
          <h2 className="font-serif text-xl text-ink-primary">{matter.title}</h2>
          {matter.next || when ? (
            <p className="text-md text-ink-secondary">
              {matter.next ? t("matters.next", { next: matter.next }) : null}
              {when ? <span className={`ml-2 tabular-nums ${when.overdue ? "font-medium text-status-danger" : "text-status-warning"}`}>{when.text}</span> : null}
            </p>
          ) : null}
          <p className="flex flex-wrap items-center gap-2 text-sm tabular-nums text-ink-muted">
            {people.length ? <span className="flex items-center gap-1">{people.map((name) => <Avatar key={name} name={name} />)}<span className="ml-1">{[...people, ...(detail.people.length > people.length ? [t("matters.people.more", { count: detail.people.length - people.length })] : [])].join(", ")}</span></span> : null}
            {matter.started ? <span>{t("matters.started", { when: short(matter.started) })}</span> : null}
            <span>{countsOf(matter)}</span>
          </p>
          {/* What was on its card on Today: a reply to write, or a nudge when it's gone quiet. */}
          {thread && !done ? (
            <span className="flex flex-wrap items-center gap-2 empty:hidden">
              {chasing(matter) ? <AskAgent context={[`mail:${thread}`]} title={t("today.chase.title")} label={t("today.chase.draft")} text={t("today.chase.ask")} /> : null}
              {matter.state === "waiting_on_you" ? <Link href={`${fullHref(mailSource(thread))}?draft`} data-testid="matter-draft" className="focus-ring press ai-glow relative inline-flex items-center self-start rounded-md px-3 py-2 text-md font-medium text-ink-primary">{t("mail.draftReply")}</Link> : null}
            </span>
          ) : null}
        </div>
      </header>
      </ContextMenu>
      {matter.work?.length || detail.done?.length ? (
        <section aria-label={t("matters.work")} className="flex flex-col gap-3 border-t border-line-subtle pt-4">
          <h3 className="text-md font-medium text-ink-primary">{t("matters.work")}</h3>
          {matter.work?.length ? <WorkList work={matter.work} onNext={onNext} /> : null}
          <DoneGroup label={t("done.label")} count={detail.done?.length ?? 0} testid="matter-work-done">
            {(detail.done ?? []).map((item) => <DoneRow key={`${item.kind}-${item.id}`} testid="work-done" title={item.title} meta={[t(`matters.work.${item.kind}` as StringKey), item.when ? short(item.when) : null].filter(Boolean).join(" · ")} />)}
          </DoneGroup>
        </section>
      ) : null}
      <Timeline detail={detail} startRef={startRef} />
      {(detail.related ?? []).length ? (
        <section aria-label={t("matters.related")} className="flex flex-col gap-3 border-t border-line-subtle pt-4">
          <h3 className="text-md font-medium text-ink-primary">{t("matters.related")}</h3>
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
        <section aria-label={t("matters.files")} className="flex flex-col gap-3 border-t border-line-subtle pt-4">
          <h3 className="text-md font-medium text-ink-primary">{t("matters.files")}</h3>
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
      <section aria-label={t("matters.together")} className="flex flex-col gap-3 border-t border-line-subtle pt-4">
        <Button variant="quiet" className="-ml-3 self-start py-px" aria-expanded={together} onClick={() => setTogether(!together)}>{tn("matters.together.fold", detail.threads.length)}</Button>
        {together ? (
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
        ) : null}
      </section>
      </div>
      </div>
      {done ? <DoneBar matter={matter} position={position} /> : <DecisionBar matter={matter} position={position} onNext={onNext} />}
    </article>
  );
}

/** How tall the matters can be so the page itself never scrolls: from where they start down to
 * the bottom of the sheet, stopping above the Ask Posty button where it sits over them. Only
 * when the list and the matter sit side by side; stacked, the page scrolls as usual. */
function useFillHeight(box: { current: HTMLElement | null }): number | undefined {
  const [height, setHeight] = useState<number>();
  useLayoutEffect(() => {
    const el = box.current;
    const page = el?.closest("main");
    if (!el || !page) return;
    const measure = () => {
      if (getComputedStyle(el).gridTemplateColumns.split(" ").length < 2) return setHeight(undefined);
      let below = 0;
      for (let up: HTMLElement | null = el.parentElement; up && up !== page; up = up.parentElement) below += parseFloat(getComputedStyle(up).paddingBottom) || 0;
      const box = el.getBoundingClientRect();
      const sheet = page.getBoundingClientRect();
      let bottom = sheet.bottom - below;
      const pill = document.querySelector<HTMLElement>("[data-testid=assistant-pill]")?.getBoundingClientRect();
      if (pill && pill.left < box.right && pill.top < bottom) bottom = Math.min(bottom, pill.top - (sheet.bottom - pill.bottom));
      const top = box.top - sheet.top + page.scrollTop;
      setHeight(Math.max(Math.floor(bottom - sheet.top - top), Math.floor(page.clientHeight / 2)));
    };
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(page);
    if (el.parentElement) watch.observe(el.parentElement.parentElement ?? el.parentElement);
    return () => watch.disconnect();
  }, [box]);
  return height;
}

// Open matters by who moves next: the person first, then others, then what's only worth knowing.
const GROUP_ORDER: Record<MatterRow["state"], number> = { waiting_on_you: 0, waiting_on_others: 1, fyi: 2, done: 3 };
const SHOWS: Record<Exclude<MattersShow, "open" | "done">, MatterRow["state"]> = { you: "waiting_on_you", others: "waiting_on_others", fyi: "fyi" };

/** The Matters page (2026-11-29): two tabs. Matters, each with its own suggestions; and
 * Approvals, everything else waiting for a yes: agents' questions, actions they ask to take, and
 * suggestions that aren't in a matter. Today's counts open either one. */
export function MattersScreen() {
  const { tab, setTab } = useMattersView();
  const open = useMatterList(false).data?.matters.length ?? 0;
  const waiting = useWaitingCount();
  return (
    <div className="mx-auto flex max-w-page flex-col gap-4 p-6">
      <h1 className="sr-only">{t("nav.matters")}</h1>
      <Tabs
        label={t("matters.tabs.label")}
        value={tab}
        onValueChange={(next) => setTab(next as MattersTabName)}
        tabs={[
          { value: "matters", label: t("matters.tab.list", { count: open }), content: <MattersList /> },
          { value: "approvals", label: t("matters.tab.approvals", { count: waiting }), content: <ApprovalsList count={waiting} /> },
        ]}
      />
    </div>
  );
}

function ApprovalsList({ count }: { count: number }) {
  return <div className="max-w-reading">{count ? <WaitingOnYou bare /> : <EmptyState done icon="approvals" title={t("approvals.empty.title")} description={t("approvals.empty.description")} />}</div>;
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
  const box = useRef<HTMLDivElement>(null);
  const height = useFillHeight(box);
  useLayoutEffect(() => {
    if (height) box.current?.style.setProperty("--matters-fill", `${height}px`);
  }, [height]);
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
      <div ref={box} className={`grid gap-4 md:grid-cols-matters ${height ? "h-matters-fill" : "items-start"}`}>
        <aside aria-label={t("matters.list.label")} className="flex min-h-0 flex-col gap-2 rounded-lg bg-surface-sunken p-2">
          <div className="px-1 pt-1">
            <Select quiet label={t("matters.list.which")} value={show} options={options} onChange={(next) => choose(next as MattersShow)} />
          </div>
          {list.isPending ? <Skeleton className="h-6 w-full" /> : null}
          {list.isSuccess && !rows.length ? <p className="p-3 text-md text-ink-muted">{t(show === "done" ? "matters.done.empty" : "matters.group.empty")}</p> : null}
          <Wheel
            label={t("matters.list.label")}
            testid={show === "done" ? "matters-done" : "matter-list"}
            items={rows}
            keyOf={(row) => row.id}
            current={at}
            onSettle={(index) => {
              const row = rows[index];
              if (row) openMatter(row.id);
            }}
          >
            {(row, selected) => <ListItem matter={row} selected={selected} onlySuggested={onlySuggested.has(row.id)} changed={changed.has(row.id)} onPick={() => openMatter(row.id)} />}
          </Wheel>
          {rows.length > 1 ? <p className="px-2 pb-1 text-sm text-ink-muted">{t("matters.list.hint")}</p> : null}
        </aside>
        <div className="flex min-h-0 min-w-0 flex-col">
          {id === null ? <EmptyState icon="tasks" title={t("matters.pick")} /> : null}
          {!shown && detail.isPending && id !== null ? <Skeleton className="h-7 w-full" /> : null}
          {detail.isError ? <ErrorState title={t("matters.notFound")} onRetry={() => void detail.refetch()} /> : null}
          {shown && id !== null ? <Detail detail={shown} position={t("matters.position", { at: Math.max(at, 0) + 1, count: rows.length })} onNext={onward} /> : null}
        </div>
      </div>
  );
}
