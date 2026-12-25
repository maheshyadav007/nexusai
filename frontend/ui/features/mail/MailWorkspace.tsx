"use client";

import { useLeadName } from "@/ui/client/home";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useParams, usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import type { ThreadRow } from "@/ui/client/contracts.generated";
import { allThreads, useCategories, useGetMoreFromFolder, useMailAccounts, useMailFolders, useSearch, useSetCategory, useSetFlag, useSetRead, useThreadPages, PAGE_SIZE, type FolderRole } from "@/ui/client/mail";
import { typing } from "@/ui/features/assistant/Shortcuts";
import { Checkbox } from "@/ui/primitives/Checkbox";
import { Menu } from "@/ui/primitives/Menu";
import { useToast } from "@/ui/primitives/Toast";
import type { IconName } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { IconButton } from "@/ui/primitives/IconButton";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Input } from "@/ui/primitives/Input";
import { PageBar } from "@/ui/primitives/Page";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t, type StringKey } from "@/ui/strings";
import { Composer } from "./Composer";
import { FolderTabs, InnerFolderTabs } from "./FolderTabs";
import { NoAccount, SyncNotice, SyncProblem } from "./MailList";
import { ListOrderContext, PickedContext, usePublishOrder } from "./listOrder";
import { useMoveWithUndo } from "./threadActions";
import { ThreadRowView, type RowPick } from "./ThreadRowView";
import { TagFilter, tagOperators } from "./TagFilter";

const ROW_ESTIMATE = 107;
const FIRST_PAGE = [0];

const FOLDERS: Readonly<Record<string, { title: StringKey; icon: IconName; empty: StringKey; role: FolderRole }>> = {
  priority: { title: "nav.priority", icon: "priorityView", empty: "mail.empty.priority", role: "priority" },
  // The two homes: everything the AI reads, and everything kept from it.
  inbox: { title: "nav.home.inbox", icon: "inbox", empty: "mail.empty.reads", role: "reads" },
  kept: { title: "nav.home.kept", icon: "keptFromAi", empty: "mail.empty.kept", role: "kept" },
  important: { title: "nav.important", icon: "important", empty: "mail.empty.important", role: "important" },
  starred: { title: "nav.starred", icon: "starred", empty: "mail.empty.starred", role: "starred" },
  all: { title: "nav.allMail", icon: "inbox", empty: "mail.empty.inbox", role: "all" },
  sent: { title: "nav.sent", icon: "sent", empty: "mail.empty.sent", role: "sent" },
  archive: { title: "nav.archive", icon: "archive", empty: "mail.empty.archive", role: "archive" },
  trash: { title: "nav.trash", icon: "trash", empty: "mail.empty.trash", role: "trash" },
};

export function NewMessage() {
  const [open, setOpen] = useState(false);
  return (
    <Dialog title={t("mail.compose")} shape="drawer" open={open} onOpenChange={setOpen} trigger={<IconButton icon="edit" label={t("mail.new")} />}>
      <Composer initial={{}} onDone={() => setOpen(false)} />
    </Dialog>
  );
}

export function NothingOpen() {
  return (
    <div className="flex h-full items-center justify-center p-6">
      <p className="text-md text-ink-muted">{t("mail.nothingOpen")}</p>
    </div>
  );
}

/** What select all can take: the rows on screen, how many there are in all, and a way to get them all. */
interface Scope { rows: readonly ThreadRow[]; total: number; all: () => Promise<readonly ThreadRow[]> }
const NO_SCOPE: Scope = { rows: [], total: 0, all: async () => [] };

/** The ticked conversations, by id, in the order they were ticked. */
type Picked = ReadonlyMap<number, ThreadRow>;

interface Selection {
  picked: Picked;
  /** Tick or untick one row; with shift, every loaded row from the last one ticked. */
  pick: (rows: readonly ThreadRow[], index: number, checked: boolean, shift: boolean) => void;
}

function useSelection(reset: string): Selection & { clear: () => void; set: (rows: readonly ThreadRow[]) => void } {
  const [picked, setPicked] = useState<Picked>(new Map());
  const last = useRef<number | null>(null);
  // Another folder starts with nothing ticked.
  useEffect(() => { setPicked(new Map()); last.current = null; }, [reset]);
  const pick = useCallback((rows: readonly ThreadRow[], index: number, checked: boolean, shift: boolean) => {
    const from = shift && last.current !== null ? Math.min(last.current, index) : index;
    const to = shift && last.current !== null ? Math.max(last.current, index) : index;
    setPicked((current) => {
      const next = new Map(current);
      for (const row of rows.slice(from, to + 1)) {
        if (checked) next.set(row.id, row);
        else next.delete(row.id);
      }
      return next;
    });
    last.current = index;
  }, []);
  return { picked, pick, clear: () => setPicked(new Map()), set: (rows) => setPicked(new Map(rows.map((row) => [row.id, row]))) };
}

const rowPick = (selection: Selection, rows: readonly ThreadRow[], index: number, thread: ThreadRow): RowPick => ({
  checked: selection.picked.has(thread.id),
  selecting: selection.picked.size > 0,
  onChange: (checked, shift) => selection.pick(rows, index, checked, shift),
});

/** In place of the list's title while rows are ticked: what can be done to all of them at once. */
function BulkBar({ picked, scope, from, onSet, onClear, children }: { picked: Picked; scope: RefObject<Scope>; from: "inbox" | "archive"; onSet: (rows: readonly ThreadRow[]) => void; onClear: () => void; children?: ReactNode }) {
  const threads = [...picked.values()];
  const moveWithUndo = useMoveWithUndo();
  const setRead = useSetRead();
  const setFlag = useSetFlag();
  const setCategory = useSetCategory();
  const categories = useCategories();
  const anyUnread = threads.some((thread) => thread.unread_count > 0);
  const allStarred = threads.every((thread) => thread.flagged);
  const { total, all } = scope.current ?? NO_SCOPE;
  const failed = useToast();
  const done = (run: () => void) => () => { run(); onClear(); };
  const folders = (categories.data?.categories ?? []).map((item) => ({ id: item.name, label: item.name, onSelect: done(() => threads.forEach((thread) => setCategory.mutate({ id: thread.id, category: item.name }))) }));
  return (
    <div role="toolbar" aria-label={t("mail.bulk.label")} className="flex h-header shrink-0 items-center justify-between gap-2 border-b border-line-subtle pl-3 pr-2">
      <span className="flex min-w-0 items-center gap-2 text-md font-medium text-ink-primary">
        {/* The whole folder, not only the rows loaded so far. */}
        <Checkbox label={t("mail.selectAll")} hideLabel checked={total > 0 && picked.size >= total} onChange={(checked) => (checked ? void all().then(onSet, (error: Error) => failed({ title: error.message, tone: "danger" })) : onClear())} />
        <span className="tabular-nums">{t("mail.selected", { count: threads.length })}</span>
      </span>
      {/* The folders stay, so ticked rows can be dropped on one. */}
      {children}
      <span className="flex shrink-0 items-center">
        <IconButton icon="archive" label={t("mail.archive")} onClick={done(() => moveWithUndo(threads, "archive", from))} />
        <IconButton icon="trash" label={t("mail.delete")} onClick={done(() => moveWithUndo(threads, "trash", from))} />
        <IconButton icon="markUnread" label={t(anyUnread ? "mail.markRead" : "mail.markUnread")} onClick={done(() => threads.forEach((thread) => setRead.mutate({ id: thread.id, read: anyUnread })))} />
        <IconButton icon="starred" filled={allStarred} label={t(allStarred ? "mail.unflag" : "mail.flag")} onClick={done(() => threads.forEach((thread) => setFlag.mutate({ id: thread.id, flagged: !allStarred })))} />
        <Menu label={t("mail.moveTo")} items={folders} trigger={<IconButton icon="folder" label={t("mail.moveTo")} />} />
        <IconButton icon="close" label={t("mail.clearSelection")} onClick={onClear} />
      </span>
    </div>
  );
}

const FILTERS = [
  { id: "unread", label: "mail.filter.unread", operator: "is:unread" },
  { id: "starred", label: "mail.filter.starred", operator: "is:starred" },
  { id: "attachments", label: "mail.filter.attachments", operator: "has:attachment" },
] as const satisfies readonly { id: string; label: StringKey; operator: string }[];
// The filter's chips: compact words, one size for all of them.
const CHIP = "shrink-0 px-2 py-1 text-sm";

/** j/k move through the list, Enter opens; e, #, s, u act on the row in focus, x ticks it. */
function useListKeys(list: RefObject<HTMLUListElement | null>, act: (key: string, row: HTMLElement) => void) {
  const latest = useRef(act);
  latest.current = act;
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || typing(event.target) || !list.current) return;
      if (document.querySelector("[role=dialog], [role=menu]")) return;
      // With a conversation open, the reader takes j and k: the next or previous conversation.
      if (document.querySelector("[data-reading]")) return;
      const links = [...list.current.querySelectorAll<HTMLAnchorElement>("[data-testid=thread-row] a[href]")];
      if (!links.length) return;
      const at = links.findIndex((link) => link === document.activeElement || link.closest("li")?.contains(document.activeElement));
      if (event.key === "j" || event.key === "k") {
        event.preventDefault();
        // Before any row has the focus, the first row is where the cursor is.
        const next = Math.min(links.length - 1, Math.max(0, (at < 0 ? 0 : at) + (event.key === "j" ? 1 : -1)));
        links[next]?.focus();
        links[next]?.scrollIntoView({ block: "nearest" });
        return;
      }
      const row = at >= 0 ? links[at]?.closest("li") : null;
      if (row && ["e", "#", "s", "u", "x"].includes(event.key)) {
        event.preventDefault();
        latest.current(event.key, row);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [list]);
}

/** Tells the reader beside the list which conversations come before and after. */
function usePublish(rows: readonly (ThreadRow | undefined)[]) {
  const publish = usePublishOrder();
  const ids = rows.filter((row): row is ThreadRow => Boolean(row)).map((row) => row.id);
  const key = ids.join(",");
  useEffect(() => publish?.(ids), [key, publish]);
}

/** What a key does to one row, by its place in the rows loaded. */
function useRowKeys(rows: () => readonly ThreadRow[], selection: Selection, from: "inbox" | "archive") {
  const moveWithUndo = useMoveWithUndo();
  const setRead = useSetRead();
  const setFlag = useSetFlag();
  return (key: string, row: HTMLElement) => {
    const index = Number(row.dataset.index);
    const all = rows();
    const thread = all[index];
    if (!thread) return;
    if (key === "e") moveWithUndo([thread], "archive", from);
    if (key === "#") moveWithUndo([thread], "trash", from);
    if (key === "s") setFlag.mutate({ id: thread.id, flagged: !thread.flagged });
    if (key === "u") setRead.mutate({ id: thread.id, read: thread.unread_count > 0 });
    if (key === "x") selection.pick(all, index, !selection.picked.has(thread.id), false);
  };
}

/** A quick search inside the folder on screen, in place of its list. */
function FilteredList({ text, words, role, category, location, base, title, selection, scope, from }: { text: string; words: string; role: FolderRole; category: string | null; location: string | null; base: string; title: string; selection: Selection; scope: RefObject<Scope>; from: "inbox" | "archive" }) {
  const pathname = usePathname();
  const list = useRef<HTMLUListElement>(null);
  const search = useSearch({ query: text, ...(category ? { category } : {}), ...(location ? { location } : { folder: role }) }, true);
  const hits = search.data?.hits ?? [];
  const rows = hits.map((hit) => hit.thread);
  // shortcut: a filtered list holds at most one page of matches (the search's limit), so select all takes those.
  scope.current = { rows, total: rows.length, all: async () => rows };
  usePublish(rows);
  useListKeys(list, useRowKeys(() => rows, selection, from));
  return (
    <div data-under-bar className="min-h-0 flex-1 overflow-y-auto">
      {search.isPending ? <div className="p-3"><Skeleton className="h-6 w-full" /></div> : null}
      {search.isSuccess && !hits.length ? <div className="p-3"><EmptyState icon="search" title={t("search.none")} /></div> : null}
      <ul ref={list} aria-label={title}>
        {hits.map((hit, index) => (
          <li key={hit.thread.id} data-index={index} data-testid="thread-row" className="border-b border-line-subtle">
            <ThreadRowView thread={hit.thread} excerpt={hit.excerpt} {...(words ? { highlight: words } : {})} href={`${base}/${hit.thread.id}`} active={pathname === `${base}/${hit.thread.id}`} pick={rowPick(selection, rows, index, hit.thread)} from={from} />
          </li>
        ))}
      </ul>
    </div>
  );
}

const DAYS = ["today", "yesterday", "earlier"] as const;
type DayName = (typeof DAYS)[number];

/** Which of the list's days a date falls on, by the person's own calendar. */
function dayName(iso: string): DayName {
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  const at = new Date(iso).getTime();
  if (at >= start.getTime()) return "today";
  start.setDate(start.getDate() - 1);
  return at >= start.getTime() ? "yesterday" : "earlier";
}

/** The theme's control height in pixels, as the density setting makes it. */
function useControlHeight(): number {
  const [height, setHeight] = useState(0);
  useEffect(() => {
    const read = () => setHeight(parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--space-control")) || 0);
    read();
    const watch = new MutationObserver(read);
    watch.observe(document.documentElement, { attributes: true, attributeFilter: ["data-density"] });
    return () => watch.disconnect();
  }, []);
  return height;
}

/** Why a conversation is in Priority, in a few words, so the view never seems random. */
function priorityReason(thread: ThreadRow, inPriority: ReadonlySet<string>): string {
  if (thread.status === "waiting_on_you") return t("mail.priority.why.waiting");
  if (thread.status === "waiting_on_others") return t("mail.priority.why.others");
  if (thread.importance === "high") return t("mail.priority.why.important");
  const folder = [thread.category, ...(thread.extra_categories ?? [])].find((name) => name && inPriority.has(name));
  if (folder) return t("mail.priority.why.folder", { name: folder });
  // In no folder; otherwise it's here for a task still to do.
  return !thread.category && !thread.extra_categories?.length ? t("mail.priority.why.unfiled") : t("mail.priority.why.waiting");
}

function ThreadList({ title, role, category, location, base, icon, empty, selection, scope, from }: { title: string; role: FolderRole; category: string | null; location: string | null; base: string; icon: IconName; empty: StringKey; selection: Selection; scope: RefObject<Scope>; from: "inbox" | "archive" }) {
  const scroller = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const categories = useCategories();
  const inPriority = new Set((categories.data?.categories ?? []).filter((item) => item.in_priority).map((item) => item.name));
  const pathname = usePathname();
  const [rowHeight, setRowHeight] = useState(ROW_ESTIMATE);
  const [first] = useThreadPages(role, category, location, FIRST_PAGE);
  const count = first?.data?.total ?? 0;
  // Rows are all one height and never measured one by one. Measuring moves the list under a
  // scrollbar being dragged, so the thumb would stop following the mouse.
  // A day's heading (Today, Yesterday, Earlier) sits on the first row of its day, one control
  // tall, so a row with one is that much taller and every other row stays one height (2026-12-14).
  const dayHeight = useControlHeight();
  const pagesRef = useRef<ReturnType<typeof useThreadPages>>([]);
  const wantedRef = useRef<number[]>([]);
  const loadedAt = (index: number) => pagesRef.current[wantedRef.current.indexOf(Math.floor(index / PAGE_SIZE))]?.data?.threads[index % PAGE_SIZE];
  const opensDay = (index: number): DayName | null => {
    const thread = loadedAt(index);
    if (!thread) return null;
    const day = dayName(thread.last_date);
    const before = index ? loadedAt(index - 1) : null;
    if (index && !before) return null;
    return !before || DAYS.indexOf(dayName(before.last_date)) < DAYS.indexOf(day) ? day : null;
  };
  const virtual = useVirtualizer({ count, getScrollElement: () => scroller.current, estimateSize: (index) => rowHeight + (opensDay(index) ? dayHeight : 0), overscan: 10 });
  const items = virtual.getVirtualItems();
  const wanted = [...new Set(items.map((item) => Math.floor(item.index / PAGE_SIZE)))];
  const pages = useThreadPages(role, category, location, wanted);
  pagesRef.current = pages;
  wantedRef.current = wanted;
  const rowAt = loadedAt;
  // Where the headings fall changes as pages load; the list is placed again only then.
  const days = items.map((item) => opensDay(item.index) ?? "").join(",");
  // Every row loaded, at its place in the list, for shift-click, select all and the keys.
  const rows: ThreadRow[] = [];
  pages.forEach((page, at) => page?.data?.threads.forEach((thread, offset) => { rows[(wanted[at] ?? 0) * PAGE_SIZE + offset] = thread; }));
  scope.current = { rows: rows.filter(Boolean), total: count, all: () => allThreads(role, category, location) };
  usePublish(rows);
  useListKeys(list, useRowKeys(() => rows, selection, from));
  // The real height comes from text size, so it's read from one row, and only when it changes.
  useEffect(() => virtual.measure(), [rowHeight, dayHeight, days, virtual]);
  // Rows can differ by a pixel or two (an emoji's fallback font on Linux), so the smallest is kept.
  // Taking whichever row is on top re-placed the list on every scroll, until React gave up (error 185).
  const smallest = useRef(Infinity);
  const measureOne = useCallback((row: Element | null) => {
    // The row itself, without a day's heading above it.
    const height = row?.querySelector("[data-row]")?.getBoundingClientRect().height;
    if (height && height < smallest.current) {
      smallest.current = height;
      setRowHeight(height);
    }
  }, []);
  // A new text size or density makes every row a new height: measure again from scratch.
  useEffect(() => {
    const watch = new MutationObserver(() => {
      smallest.current = Infinity;
      measureOne(list.current);
    });
    watch.observe(document.documentElement, { attributes: true });
    return () => watch.disconnect();
  }, [measureOne]);
  // Virtual rows are placed by live measurements, which only a style can carry.
  const total = { height: virtual.getTotalSize() };
  return (
    <>
      {first?.isPending ? (
        <div aria-busy className="flex flex-col gap-3 p-3">
          <Skeleton className="h-6 w-full" />
          <Skeleton className="h-6 w-full" />
        </div>
      ) : null}
      {first?.isError && !first.data ? <div className="p-3"><ErrorState title={t("mail.list.error")} onRetry={() => void first.refetch()} /></div> : null}
      {first?.isSuccess && count === 0 ? <div className="p-3"><EmptyState icon={icon} title={t(empty)} /></div> : null}
      <div ref={scroller} data-under-bar className="min-h-0 flex-1 overflow-y-auto">
        <ul ref={list} aria-label={title} {...{ style: total }} className="relative w-full">
          {items.map((item) => {
            const thread = rowAt(item.index);
            const place = { transform: `translateY(${item.start}px)` };
            const at = Math.floor(item.index / PAGE_SIZE);
            const page = pages[wanted.indexOf(at)];
            // A page that still fails says so once, on its first row in view.
            const firstInView = items.find((one) => Math.floor(one.index / PAGE_SIZE) === at && one.end > (virtual.scrollOffset ?? 0))?.index === item.index;
            if (!thread && page?.isError && !page.isFetching && firstInView) {
              return (
                <li key={`failed-${item.index}`} {...{ style: { ...place, height: item.size } }} data-testid="page-error" className="absolute left-0 top-0 flex w-full items-center justify-between gap-2 border-b border-line-subtle p-3 text-sm text-ink-secondary">
                  <span role="alert">{t("mail.list.pageError")}</span>
                  <Button variant="quiet" onClick={() => void page.refetch()}>{t("error.retry")}</Button>
                </li>
              );
            }
            if (!thread) {
              return (
                <li key={`waiting-${item.index}`} {...{ style: { ...place, height: item.size } }} className="absolute left-0 top-0 flex w-full flex-col justify-center gap-2 border-b border-line-subtle p-3">
                  <Skeleton className="h-4 w-full" />
                  <Skeleton className="h-4 w-full" />
                </li>
              );
            }
            const href = `${base}/${thread.id}`;
            const day = opensDay(item.index);
            return (
              <li key={thread.id} data-index={item.index} ref={item.index === items[0]?.index ? measureOne : null} {...{ style: place }} data-testid="thread-row" className="absolute left-0 top-0 w-full">
                {day ? <h2 data-testid="mail-day" className="flex h-control items-end border-b border-line-subtle px-4 pb-1 text-sm text-ink-muted">{t(`mail.day.${day}`)}</h2> : null}
                <div data-row><ThreadRowView thread={thread} href={href} active={pathname === href} pick={rowPick(selection, rows, item.index, thread)} from={from} {...(role === "priority" ? { reason: priorityReason(thread, inPriority) } : {})} /></div>
              </li>
            );
          })}
        </ul>
      </div>
    </>
  );
}

/** A folder or a category: its conversations on the left, the open one on the right. */
/** A folder on the server that's only partly here says so, and can fetch the rest. */
function FolderProgress({ name }: { name: string }) {
  const folders = useMailFolders();
  const more = useGetMoreFromFolder();
  const row = folders.data?.folders.find((item) => item.name === name);
  const left = (row?.on_server ?? 0) - (row?.here ?? 0);
  if (!row || left <= 0) return null;
  return (
    <div data-testid="folder-progress" className="flex flex-wrap items-center justify-between gap-2 border-b border-line-subtle px-4 py-2 text-sm text-ink-secondary">
      <span className="tabular-nums">{t("mail.folder.here", { here: (row.here ?? 0).toLocaleString(), total: (row.on_server ?? 0).toLocaleString() })}</span>
      <Button variant="quiet" size="inline" loading={more.isPending} onClick={() => more.mutate({ folder: name })}>{t("mail.folder.getRest")}</Button>
    </div>
  );
}

export function MailWorkspace({ folder, category = null, location = null, children }: { folder: string; category?: string | null; location?: string | null; children: ReactNode }) {
  const accounts = useMailAccounts();
  const lead = useLeadName();
  const params = useParams();
  const shown = FOLDERS[folder] ?? (FOLDERS.all as NonNullable<(typeof FOLDERS)[string]>);
  // A folder shows what's in the inbox on either side: "reads" would hide a Kept private folder's mail.
  const role: FolderRole = category ? "inbox" : shown.role;
  const title = category ?? location?.split("/").pop() ?? t(shown.title, { agent: lead });
  const base = location ? `/mail/folder/${encodeURIComponent(location)}` : category ? `/mail/category/${encodeURIComponent(category)}` : `/mail/${folder}`;
  const reading = Boolean(params.thread);
  const [filter, setFilter] = useState("");
  // The filter waits behind an icon, so the list starts clean; it stays open while it holds words.
  const [filtering, setFiltering] = useState(false);
  const [only, setOnly] = useState<ReadonlySet<string>>(new Set());
  const [tags, setTags] = useState<ReadonlySet<string>>(new Set());
  const closeFilter = () => { setFilter(""); setOnly(new Set()); setTags(new Set()); setFiltering(false); };
  const query = [filter.trim(), ...FILTERS.filter((item) => only.has(item.id)).map((item) => item.operator), ...tagOperators(tags)].filter(Boolean).join(" ");
  const selection = useSelection(base);
  const scope = useRef<Scope>(NO_SCOPE);
  const [ids, setIds] = useState<readonly number[]>([]);
  const order = { ids, base, publish: setIds };
  const from = folder === "archive" ? "archive" : "inbox";
  if (accounts.data && !accounts.data.active) {
    return (
      <div className="mx-auto max-w-content p-6">
        <h1 className="mb-4 text-xl font-medium text-ink-primary">{title}</h1>
        <NoAccount />
      </div>
    );
  }
  return (
    <ListOrderContext.Provider value={order}>
    <PickedContext.Provider value={selection.picked}>
    <div className="mail-page flex h-full flex-col">
      {selection.picked.size ? <BulkBar picked={selection.picked} scope={scope} from={from} onSet={selection.set} onClear={selection.clear}><FolderTabs folder={folder} category={category} /></BulkBar> : (
        <PageBar
          title={title}
          end={
            <>
              <SyncNotice />
              <IconButton icon="search" label={t("mail.filter")} aria-expanded={filtering} className={filtering ? "bg-selected text-ink-primary" : ""} onClick={() => (filtering ? closeFilter() : setFiltering(true))} />
              <NewMessage />
            </>
          }
        >
          <FolderTabs folder={folder} category={category} />
        </PageBar>
      )}
    {/* With room, the list and what's open side by side; beside the chat or on a small window, one at a time. */}
    <div className="flex min-h-0 flex-1">
      <section aria-label={title} data-reading-now={reading || undefined} className="mail-list min-h-0 shrink-0 flex-col border-line-subtle">
        <InnerFolderTabs folder={folder} category={category} />
        {location ? <FolderProgress name={location} /> : null}
        {filtering ? (
          // The field on its own line, the chips under it: a list is too narrow for both on one, and
          // the gap leaves the field's focus ring room.
          <div className="flex shrink-0 flex-col gap-2 border-b border-line-subtle px-3 py-2">
            <Input autoFocus type="search" aria-label={t("mail.filter")} placeholder={t("mail.filter.placeholder")} value={filter} onChange={(event) => setFilter(event.target.value)} onKeyDown={(event) => { if (event.key === "Escape") closeFilter(); }} />
            <div className="flex flex-wrap items-center gap-1">
            <TagFilter scope={{ ...(category ? { category } : {}), ...(location ? { location } : { folder: role }) }} picked={tags} onChange={setTags} className={CHIP} />
            {FILTERS.map((item) => (
              <Button key={item.id} variant="quiet" aria-pressed={only.has(item.id)} className={`${CHIP} ${only.has(item.id) ? "bg-selected text-ink-primary" : ""}`} onClick={() => setOnly((current) => { const next = new Set(current); if (!next.delete(item.id)) next.add(item.id); return next; })}>
                {t(item.label)}
              </Button>
            ))}
            </div>
          </div>
        ) : null}
        {query ? (
          <FilteredList text={query} words={filter.trim()} role={role} category={category} location={location} base={base} title={title} selection={selection} scope={scope} from={from} />
        ) : (
          <ThreadList title={title} role={role} category={category} location={location} base={base} icon={shown.icon} empty={category || location ? "mail.empty.category" : shown.empty} selection={selection} scope={scope} from={from} />
        )}
        <SyncProblem />
      </section>
      <div data-reading-now={reading || undefined} className="mail-reader min-h-0 min-w-0 flex-1 overflow-y-auto">
        {selection.picked.size ? (
          <div className="flex h-full items-center justify-center p-6">
            <p role="status" className="text-md tabular-nums text-ink-muted">{selection.picked.size === 1 ? t("mail.selectedCount.one") : t("mail.selectedCount", { count: selection.picked.size })}</p>
          </div>
        ) : children}
      </div>
    </div>
    </div>
    </PickedContext.Provider>
    </ListOrderContext.Provider>
  );
}
