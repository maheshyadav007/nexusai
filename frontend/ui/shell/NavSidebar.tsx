"use client";

import { useSidebarState } from "./sidebarState";
import { useLeadName } from "@/ui/client/home";
import { useSessions, useUnreadAnswers } from "@/ui/client/sessions";
import { useAgentCards, useMatterList, usePlannerCounts } from "@/ui/client/work";
import { ALL_ROOMS, useRooms } from "@/ui/client/messages";
import { MailNavMenu } from "./MailNavMenu";
import type { MailCategory, MarkFolderRead } from "@/ui/client/contracts.generated";
import { FolderNav, SpamNav } from "./FolderNav";
import { HomeNav } from "./HomeNav";
import { SidebarFold } from "./SidebarFold";
import { customFolders, folderHref, isCurrentMail, spamFolders } from "./customMail";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useId, useState, type DragEvent, type ReactNode } from "react";
import { carriesThreads, draggedThreads, useMoveWithUndo } from "./mailMoves";
import { useCategories, useDrafts, useMailFolders } from "@/ui/client/mail";
import { BarIcon, Icon } from "@/ui/icons";
import { AttentionCount } from "@/ui/primitives/AttentionCount";
import { Button } from "@/ui/primitives/Button";
import { IconButton } from "@/ui/primitives/IconButton";
import { ActiveMark, CountPop } from "@/ui/primitives/Motion";
import { NewMark } from "@/ui/primitives/NewMark";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { t, tn } from "@/ui/strings";
import { NAV_INTEGRATIONS, NAV_SECTIONS, NAV_TOP, type NavItem } from "./nav";
import { NAV_ACTIVE, NAV_ROW, navRowState } from "@/ui/primitives/navRow";
import { AppMenu } from "./AppMenu";

// One highlight that glides to the row you chose.
const ACTIVE_ROW = "nav-active";
const MAIL_SECTION = "mail";
const PRIORITY = "priority";

function NavRow({ item, active, collapsed, count, attention, fresh, live = false }: { item: NavItem; active: boolean; collapsed: boolean; count: number | undefined; attention: boolean; fresh: number | undefined; live?: boolean }) {
  const label = t(item.label);
  // The link is named by its label alone ("Tasks", not "Tasks 1"); the number is described.
  const countId = useId();
  const counted = !collapsed && Boolean(count);
  const news = !collapsed && Boolean(fresh);
  // Conversations can be dropped on Archive and Trash (FO-2).
  const moveWithUndo = useMoveWithUndo();
  const [over, setOver] = useState(false);
  const bin = item.id === "archive" || item.id === "trash" ? item.id : null;
  const dropping = bin ? {
    onDragOver: (event: DragEvent) => { if (carriesThreads(event)) { event.preventDefault(); setOver(true); } },
    onDragLeave: () => setOver(false),
    onDrop: (event: DragEvent) => { if (!carriesThreads(event)) return; event.preventDefault(); setOver(false); moveWithUndo(draggedThreads(event), bin); },
  } : {};
  const describedBy = [counted ? countId : "", news ? `${countId}-new` : "", live && !collapsed ? `${countId}-live` : ""].filter(Boolean).join(" ");
  const row = (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      {...(collapsed ? { "aria-label": label } : {})}
      {...(describedBy ? { "aria-describedby": describedBy } : {})}
      {...dropping}
      className={`${NAV_ROW} ${navRowState(active)} ${over ? "bg-selected ring-1 ring-accent-fill" : ""} ${collapsed ? "justify-center" : ""}`}
    >
      {active ? <ActiveMark group={ACTIVE_ROW} className={NAV_ACTIVE} /> : null}
      <span className="relative flex min-w-0 flex-1 items-center gap-3">
        <span className={`flex shrink-0 ${active ? "" : "text-ink-secondary"}`}><BarIcon name={item.icon} filled={active} /></span>
        {collapsed ? null : <span className="min-w-0 flex-1 truncate">{label}</span>}
        {counted && count ? (
          <>
            <span aria-hidden>{attention ? <AttentionCount value={count} /> : <CountPop value={count} className="text-xs text-ink-muted" />}</span>
            {/* Hidden, so it isn't part of the link's name, yet still read as its description. */}
            <span id={countId} hidden>{t(attention ? "nav.count.attention" : "nav.count.quiet", { count })}</span>
          </>
        ) : null}
        {/* An agent working right now: one still dot, the colour its links flow in on the chart. */}
        {live && !collapsed ? (
          <>
            <span aria-hidden data-testid="nav-live" className="inline-block h-2 w-2 rounded-full bg-island-running" />
            <span id={`${countId}-live`} hidden>{t("nav.agents.running")}</span>
          </>
        ) : null}
        {/* New answers are news, not a question: their own quiet mark beside any count. */}
        {news && fresh ? (
          <>
            <span aria-hidden><NewMark count={fresh} /></span>
            <span id={`${countId}-new`} hidden>{t("nav.count.new", { count: fresh })}</span>
          </>
        ) : null}
      </span>
    </Link>
  );
  const mailRow = item.href.startsWith("/mail/") ? <MailNavMenu href={item.href} scope={{ folder: (item.id === "all-mail" ? "all" : item.id) as MarkFolderRead["folder"] }}>{row}</MailNavMenu> : row;
  return collapsed ? (
    <Tooltip content={label} side="right">
      <span className="block">{mailRow}</span>
    </Tooltip>
  ) : (
    mailRow
  );
}

function useWaitingCounts(): Readonly<Record<string, number>> {
  const sessions = useSessions("");
  const planner = usePlannerCounts();
  const waiting = (sessions.data?.sessions ?? []).filter((row) => row.status === "waiting").length;
  return { ...planner, ...(waiting ? { sessions: waiting } : {}) };
}

/** Chats with an answer the person hasn't seen, and which of them are routines' runs. */
function useNewAnswerCounts(): Readonly<Record<string, number>> {
  const items = useUnreadAnswers().data?.items ?? [];
  const routines = items.filter((item) => item.routine !== undefined && item.routine !== null).length;
  return { ...(items.length ? { sessions: items.length } : {}), ...(routines ? { schedules: routines } : {}) };
}

/** Unread conversations in each fixed mail folder, the same as any other folder shows. */
function useUnreadCounts(): Readonly<Record<string, number>> {
  const folders = useMailFolders();
  const found = folders.data?.counts ?? {};
  // Matters still open, quietly, the way a folder shows what's in it.
  const matters = useMatterList(false).data?.matters.length ?? 0;
  const messages = (useRooms(ALL_ROOMS).data?.rooms ?? []).reduce((sum, room) => sum + room.unread, 0);
  return { matters, messages, priority: found.priority ?? 0, important: found.important ?? 0, starred: found.starred ?? 0, "all-mail": found.all ?? 0, sent: found.sent ?? 0, drafts: found.drafts ?? 0, archive: found.archive ?? 0, trash: found.trash ?? 0 };
}

/** The system folders, needed now and then: Important, All mail, Archive, Spam and Trash, and
 *  the labels and folders of the mail account itself. Those come from the server, have no rules
 *  and can hold mail from both sides, so they sit here rather than in a home. */
function MoreNav({ items, row }: { items: NavItem[]; row: (item: NavItem) => React.ReactNode }) {
  const pathname = usePathname();
  const folders = useMailFolders();
  const categories = useCategories();
  const spam = spamFolders(folders.data?.folders ?? [], pathname);
  const labels = customFolders(folders.data?.folders ?? [], pathname, categories.data?.categories ?? []);
  if (!items.length && !spam.length && !labels.length) return null;
  const holdsActive = items.some((item) => isCurrentMail(pathname, item.href)) || [...spam, ...labels].some((folder) => isCurrentMail(pathname, folderHref(folder.name)));
  return (
    <SidebarFold id="more" label={t("nav.more")} remember={false} holdsActive={holdsActive}>
      <ul className="flex flex-col gap-px">{items.map(row)}</ul>
      <SpamNav />
      {labels.length ? <div className="mt-2 flex flex-col gap-1"><h3 className="px-2 text-xs text-ink-muted">{t("nav.labels")}</h3><FolderNav collapsed={false} /></div> : null}
    </SidebarFold>
  );
}

/** Mail's rows with the two homes right after Priority: one tree of folders under each. */
function withHomes(items: readonly NavItem[], row: (item: NavItem) => React.ReactNode, collapsed: boolean) {
  const homes = (["reads", "kept"] as const).map((side) => <li key={`home-${side}`}><HomeNav side={side} collapsed={collapsed} /></li>);
  const at = items.findIndex((item) => item.id === PRIORITY);
  if (at < 0) return [...homes, ...items.map(row)];
  return [...items.slice(0, at + 1).map(row), ...homes, ...items.slice(at + 1).map(row)];
}

// Whether the sidebar is the narrow rail, for what's put into it from outside the shell.
const Collapsed = createContext(false);
export const useSidebarCollapsed = () => useContext(Collapsed);

export function NavSidebar({ counts, setup, search }: { counts?: Readonly<Record<string, number>>; setup?: ReactNode; search?: ReactNode }) {
  const pathname = usePathname();
  // A section can be named for the lead agent, as Posty's is.
  const lead = useLeadName();
  const waiting = useWaitingCounts();
  const unread = useUnreadCounts();
  const fresh = useNewAnswerCounts();
  const running = (useAgentCards().data?.cards ?? []).some((card) => card.now?.state === "working");
  const drafts = useDrafts();
  const draftCount = (drafts.data?.drafts.length ?? 0) + (unread.drafts ?? 0);
  const sections = NAV_SECTIONS;
  // No icon strip any more: pinned beside the page, or put away and peeked at (2026-12-05).
  const collapsed = false;
  const { pinned, ready, peek, setPeek, toggle, startPeek, cancelPeek, stayOpen, endPeek } = useSidebarState();
  useEffect(() => {
    if (!peek) return;
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") setPeek(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [peek, setPeek]);
  const away = !pinned && !peek;

  const row = (item: NavItem) => {
    const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
    return (
      <li key={item.id}>
        <NavRow item={item} active={active} collapsed={collapsed} count={(counts ?? { ...unread, ...waiting })[item.id]} attention={item.id in waiting} fresh={fresh[item.id]} live={item.id === "agents" && running} />
      </li>
    );
  };

  return (
    // Pinned, it has its room beside the page; put away, the room closes and the sidebar waits off
    // the left edge, sliding in over the page while the pointer is on it.
    <div data-ready={ready || undefined} className={`sidebar-room relative h-full shrink-0 overflow-hidden ${pinned ? "w-sidebar" : "w-0"}`}>
    {pinned ? null : <div aria-hidden data-testid="sidebar-edge" className="sidebar-edge fixed bottom-0 left-0 z-dialog w-4" onPointerEnter={startPeek} onPointerLeave={cancelPeek} />}
    <nav
      aria-label={t("nav.label")}
      data-peek={peek && !pinned ? "true" : undefined}
      inert={away}
      onPointerEnter={pinned ? undefined : stayOpen}
      onPointerLeave={pinned ? undefined : endPeek}
      className={`flex h-full w-sidebar shrink-0 flex-col ${pinned ? "" : `sidebar-peek fixed bottom-0 left-0 z-dialog bg-surface-desk ${ready ? "transition-transform duration-normal" : ""} ${peek ? "shadow-overlay" : "-translate-x-full"}`}`}
    >
      {/* The name, then the button at the sidebar's right edge (asked 2026-12-14). Put away, the
          sidebar's button waits in the top bar; pointing there slides it in, a click pins it. */}
      <div className="flex h-topbar shrink-0 items-center justify-between gap-2 pl-4 pr-3">
        <span className="press-text font-sans text-lg font-semibold text-ink-primary">{t("app.name")}</span>
        {/* Pinned: put it away. Peeking: pin it, so it stays. */}
        <IconButton icon="sidebar" label={t(pinned ? "nav.collapse" : "nav.pin")} aria-expanded={pinned} onClick={toggle} />
      </div>
      {search ? <div className="shrink-0 px-2 pt-2"><Collapsed.Provider value={collapsed}>{search}</Collapsed.Provider></div> : null}
      <ul className="flex shrink-0 flex-col gap-px px-2 pb-4 pt-3">{NAV_TOP.map(row)}<Collapsed.Provider value={collapsed}>{setup}</Collapsed.Provider></ul>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain category-scroll">
        <div className="flex min-h-full flex-col gap-4 px-2 pb-2">
          {sections.map((section) => {
            const items = section.items;
            const mail = section.id === MAIL_SECTION;
            // Mail keeps the daily folders in view. Drafts shows only when there are some, and
            // the rarely needed ones wait under More, except in the narrow rail.
            const daily = mail ? items.filter((item) => (collapsed || !item.more) && (item.id !== "drafts" || draftCount > 0 || isCurrentMail(pathname, item.href))) : items;
            return (
              <section key={section.id} aria-label={t(section.label, { agent: lead })} className={mail ? "flex shrink-0 flex-col gap-px" : "shrink-0"}>
                {/* A heading sits closer to its own rows than to the group above. */}
                {collapsed || !section.heading ? null : <h2 className="press-text flex h-5 items-center px-2 font-sans text-xs text-ink-muted">{t(section.label, { agent: lead })}</h2>}
                <ul className="flex flex-col gap-px">{mail ? withHomes(daily, row, collapsed) : daily.map(row)}</ul>
                {mail && !collapsed ? <div className="flex flex-col"><MoreNav items={items.filter((item) => item.more)} row={row} /></div> : null}
              </section>
            );
          })}
        </div>
      </div>
      <div className="flex shrink-0 flex-col gap-1 p-2">
        {/* Integrations, then the account: what the app connects to, and who it's for. The tools for
            building and checking the app live in Back office, from the account menu (2026-12 look). */}
        <ul className="flex flex-col gap-px">{row(NAV_INTEGRATIONS)}</ul>
        <AppMenu collapsed={collapsed} />
      </div>
    </nav>
    </div>
  );
}
