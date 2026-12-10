"use client";

import { useLeadName } from "@/ui/client/home";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useParams, usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import type { ThreadRow } from "@/ui/client/contracts.generated";
import { useCategories, useGetMoreFromFolder, useMailAccounts, useMailFolders, useSearch, useThreadPages, PAGE_SIZE, type FolderRole } from "@/ui/client/mail";
import type { IconName } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { IconButton } from "@/ui/primitives/IconButton";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Input } from "@/ui/primitives/Input";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t, type StringKey } from "@/ui/strings";
import { Composer } from "./Composer";
import { FolderTabs } from "./FolderTabs";
import { NoAccount, SyncNotice } from "./MailList";
import { ThreadRowView } from "./ThreadRowView";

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
    <Dialog title={t("mail.compose")} shape="drawer" open={open} onOpenChange={setOpen} trigger={<Button variant="primary">{t("mail.new")}</Button>}>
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

/** A quick search inside the folder on screen, in place of its list. */
function FilteredList({ text, role, category, location, base, title }: { text: string; role: FolderRole; category: string | null; location: string | null; base: string; title: string }) {
  const pathname = usePathname();
  const search = useSearch({ query: text, ...(category ? { category } : {}), ...(location ? { location } : { folder: role }) }, true);
  const hits = search.data?.hits ?? [];
  return (
    <div data-under-bar className="min-h-0 flex-1 overflow-y-auto">
      {search.isPending ? <div className="p-3"><Skeleton className="h-6 w-full" /></div> : null}
      {search.isSuccess && !hits.length ? <div className="p-3"><EmptyState icon="search" title={t("search.none")} /></div> : null}
      <ul aria-label={title}>
        {hits.map((hit) => (
          <li key={hit.thread.id} data-testid="thread-row" className="border-b border-line-subtle">
            <ThreadRowView thread={hit.thread} excerpt={hit.excerpt} highlight={text} href={`${base}/${hit.thread.id}`} active={pathname === `${base}/${hit.thread.id}`} />
          </li>
        ))}
      </ul>
    </div>
  );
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

function ThreadList({ title, role, category, location, base, icon, empty }: { title: string; role: FolderRole; category: string | null; location: string | null; base: string; icon: IconName; empty: StringKey }) {
  const scroller = useRef<HTMLDivElement>(null);
  const categories = useCategories();
  const inPriority = new Set((categories.data?.categories ?? []).filter((item) => item.in_priority).map((item) => item.name));
  const pathname = usePathname();
  const [rowHeight, setRowHeight] = useState(ROW_ESTIMATE);
  const [first] = useThreadPages(role, category, location, FIRST_PAGE);
  const count = first?.data?.total ?? 0;
  // Rows are all one height and never measured one by one. Measuring moves the list under a
  // scrollbar being dragged, so the thumb would stop following the mouse.
  const virtual = useVirtualizer({ count, getScrollElement: () => scroller.current, estimateSize: () => rowHeight, overscan: 10 });
  const items = virtual.getVirtualItems();
  const wanted = [...new Set(items.map((item) => Math.floor(item.index / PAGE_SIZE)))];
  const pages = useThreadPages(role, category, location, wanted);
  const rowAt = (index: number) => pages[wanted.indexOf(Math.floor(index / PAGE_SIZE))]?.data?.threads[index % PAGE_SIZE];
  // The real height comes from text size, so it's read from one row, and only when it changes.
  useEffect(() => virtual.measure(), [rowHeight, virtual]);
  const measureOne = useCallback((row: HTMLLIElement | null) => {
    const height = row?.getBoundingClientRect().height;
    if (height) setRowHeight(height);
  }, []);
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
      {first?.isError ? <div className="p-3"><ErrorState title={t("mail.list.error")} onRetry={() => void first.refetch()} /></div> : null}
      {first?.isSuccess && count === 0 ? <div className="p-3"><EmptyState icon={icon} title={t(empty)} /></div> : null}
      <div ref={scroller} data-under-bar className="min-h-0 flex-1 overflow-y-auto">
        <ul aria-label={title} {...{ style: total }} className="relative w-full">
          {items.map((item) => {
            const thread = rowAt(item.index);
            const place = { transform: `translateY(${item.start}px)` };
            if (!thread) {
              return (
                <li key={`waiting-${item.index}`} {...{ style: { ...place, height: item.size } }} className="absolute left-0 top-0 flex w-full flex-col justify-center gap-2 border-b border-line-subtle p-3">
                  <Skeleton className="h-4 w-full" />
                  <Skeleton className="h-4 w-full" />
                </li>
              );
            }
            const href = `${base}/${thread.id}`;
            return (
              <li key={thread.id} data-index={item.index} ref={item.index === items[0]?.index ? measureOne : null} {...{ style: place }} data-testid="thread-row" className="absolute left-0 top-0 w-full">
                <ThreadRowView thread={thread} href={href} active={pathname === href} {...(role === "priority" ? { reason: priorityReason(thread, inPriority) } : {})} />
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
      <Button variant="quiet" className="py-px" loading={more.isPending} onClick={() => more.mutate({ folder: name })}>{t("mail.folder.getRest")}</Button>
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
  const closeFilter = () => { setFilter(""); setFiltering(false); };
  if (accounts.data && !accounts.data.active) {
    return (
      <div className="mx-auto max-w-content p-6">
        <h1 className="mb-4 text-xl font-medium text-ink-primary">{title}</h1>
        <NoAccount />
      </div>
    );
  }
  return (
    <div className="flex h-full">
      <section aria-label={title} className={`min-h-0 w-full shrink-0 flex-col border-r border-line-subtle md:flex md:w-mail-list ${reading ? "hidden" : "flex"}`}>
        <header className={`flex h-topbar shrink-0 items-center justify-between gap-3 px-4 ${folder === "inbox" || folder === "kept" || category ? "" : "border-b border-line-subtle"}`}>
          <div className="min-w-0">
            <h1 className="truncate text-lg font-medium text-ink-primary">{title}</h1>
            <SyncNotice />
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <IconButton icon="search" label={t("mail.filter")} aria-expanded={filtering} className={filtering ? "bg-selected text-ink-primary" : ""} onClick={() => (filtering ? closeFilter() : setFiltering(true))} />
            <NewMessage />
          </div>
        </header>
        <FolderTabs folder={folder} category={category} />
        {location ? <FolderProgress name={location} /> : null}
        {filtering ? (
          <div className="shrink-0 border-b border-line-subtle px-3 py-2">
            <Input autoFocus type="search" aria-label={t("mail.filter")} placeholder={t("mail.filter")} value={filter} onChange={(event) => setFilter(event.target.value)} onKeyDown={(event) => { if (event.key === "Escape") closeFilter(); }} />
          </div>
        ) : null}
        {filter.trim() ? (
          <FilteredList text={filter.trim()} role={role} category={category} location={location} base={base} title={title} />
        ) : (
          <ThreadList title={title} role={role} category={category} location={location} base={base} icon={shown.icon} empty={category || location ? "mail.empty.category" : shown.empty} />
        )}
      </section>
      <div className={`min-h-0 min-w-0 flex-1 overflow-y-auto ${reading ? "" : "hidden md:block"}`}>{children}</div>
    </div>
  );
}
