"use client";

import { useLeadName } from "@/ui/client/home";
import { ROW_SIZE } from "@/ui/primitives/rowSize";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type MouseEvent, type ReactNode } from "react";
import { useCategories, useMailFolders } from "@/ui/client/mail";
import { Icon } from "@/ui/icons";
import { HoverMenu } from "@/ui/primitives/HoverMenu";
import { Pressable } from "@/ui/primitives/Pressable";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { t } from "@/ui/strings";
import { ancestors, CALENDAR, categoryHref, FOLDERS_HREF, folderTree, isCurrentMail, partlyKept } from "./customMail";
import { FolderLink } from "./FolderLink";
import { useHiddenFolders } from "./hiddenFolders";
import { MailNavMenu } from "./MailNavMenu";
import { NewFolder } from "./NewFolder";

export const HOME_HREF = { reads: "/mail/inbox", kept: "/mail/kept" } as const;
type Side = keyof typeof HOME_HREF;

const MENU_ROW = `focus-ring flex items-center ${ROW_SIZE} rounded-md text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary`;

/** One of the two homes: Read by Posty, everything Posty reads, or Kept private, everything it never
 *  sees. The home is one row; its folders open in a menu beside it on hover, so the sidebar keeps one
 *  length (2026-12 look). A folder opens with its own mail and everything under it, and counts it all. */
export function HomeNav({ side, collapsed }: { side: Side; collapsed: boolean }) {
  const categories = useCategories();
  const folders = useMailFolders();
  const pathname = usePathname();
  const { hidden } = useHiddenFolders();
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const [making, setMaking] = useState(false);
  // Hidden folders stay one move away: the menu can show them, to bring one back.
  const [showHidden, setShowHidden] = useState(false);
  const items = categories.data?.categories ?? [];
  const kept = side === "kept";
  const href = HOME_HREF[side];
  const lead = useLeadName();
  const label = t(kept ? "nav.home.kept" : "nav.home.inbox", { agent: lead });
  const unread = folders.data?.counts?.[side] ?? 0;
  const current = items.find((item) => isCurrentMail(pathname, categoryHref(item.name)));
  const inThisHome = Boolean(current && (current.ai_reads === false) === kept);
  const link = (
    <FolderLink
      href={href}
      icon={kept ? "keptFromAi" : "readByAi"}
      tone={kept ? "kept" : "ai"}
      label={collapsed ? "" : label}
      unread={collapsed ? 0 : unread}
      // A folder of this home is open: the home is where you are.
      active={isCurrentMail(pathname, href) || inThisHome}
      detail={t(kept ? "nav.home.kept.about" : "nav.home.inbox.about")}
      opens={!collapsed}
      menu={(row) => <MailNavMenu href={href} scope={{ folder: side }} home={side}>{row}</MailNavMenu>}
    />
  );
  const holding = current ? ancestors(items, current.name) : [];
  const unfolded = new Set([...open, ...holding]);
  // Calendar has a place of its own in Kept private, never ranked with the rest.
  const all = folderTree(items, kept, unfolded).filter((row) => row.item.name !== CALENDAR);
  const hiddenHere = all.filter((row) => hidden.has(row.item.name)).length;
  const rows = showHidden ? all : all.filter((row) => !hidden.has(row.item.name));
  const calendar = items.find((item) => item.name === CALENDAR);
  const toggle = (name: string) => setOpen(() => {
    const next = new Set(unfolded);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    return next;
  });
  const menu = (close: () => void) => {
    // Choosing a folder puts the menu away; unfolding one keeps it open.
    const chose = (event: MouseEvent) => { if ((event.target as HTMLElement).closest("a") && !(event.target as HTMLElement).closest("[aria-expanded]")) close(); };
    return (
      <>
        <div className="flex max-w-menu flex-col gap-1 px-2 pb-2 pt-2">
          <p className="text-sm font-medium text-ink-primary">{t(kept ? "nav.home.kept.folders" : "nav.home.inbox.folders", { agent: lead })}</p>
          <p className="text-sm text-ink-muted">{t(kept ? "nav.home.kept.about" : "nav.home.inbox.about")}</p>
        </div>
        {/* Above the list, so a long one never pushes them out of sight. */}
        <Pressable className={MENU_ROW} onClick={() => { close(); setMaking(true); }}><Icon name="add" />{t("nav.folders.new")}</Pressable>
        <Link href={FOLDERS_HREF} className={MENU_ROW} onClick={close}><Icon name="customize" />{t("nav.folders.manage")}</Link>
        <div className="mx-1 my-1 h-px bg-line-subtle" />
        <ul className="flex flex-col gap-px" onClick={chose}>
          {rows.map(({ item, depth, children, unread: within }) => {
            const to = categoryHref(item.name);
            return (
              <li key={item.name} data-testid="nav-category">
                <FolderLink
                  href={to}
                  icon={kept ? "keptFromAi" : item.mode === "exact" ? "folderRule" : "folderSmart"}
                  tone={kept ? "kept" : partlyKept(item) ? "partly" : "ai"}
                  label={item.name}
                  unread={within}
                  active={isCurrentMail(pathname, to)}
                  depth={depth}
                  detail={[t(item.mode === "exact" ? "categories.kind.exact" : "categories.kind.smart"), ...(partlyKept(item) ? [t("nav.folder.mixed")] : [])].join(". ")}
                  {...(children ? { fold: { open: unfolded.has(item.name), toggle: () => toggle(item.name) } } : {})}
                  menu={(row) => <MailNavMenu href={to} scope={{ folder: "all", category: item.name }} category={item}>{row}</MailNavMenu>}
                />
              </li>
            );
          })}
          {kept ? (
            <li data-testid="nav-calendar">
              <FolderLink
                href={categoryHref(CALENDAR)}
                icon="calendar"
                tone="kept"
                label={t("nav.calendar")}
                unread={calendar?.unread ?? 0}
                active={isCurrentMail(pathname, categoryHref(CALENDAR))}
                detail={t("nav.calendar.about")}
                {...(calendar ? { menu: (row: ReactNode) => <MailNavMenu href={categoryHref(CALENDAR)} scope={{ folder: "all", category: CALENDAR }} category={calendar}>{row}</MailNavMenu> } : {})}
              />
            </li>
          ) : null}
        </ul>
        {hiddenHere ? (
          <Pressable aria-expanded={showHidden} className={`${MENU_ROW} text-sm text-ink-muted`} onClick={() => setShowHidden(!showHidden)}>
            {t(showHidden ? "nav.folders.hideHidden" : "nav.folders.showHidden", { count: hiddenHere })}
          </Pressable>
        ) : null}
      </>
    );
  };
  const row = <HoverMenu row={link} label={t("nav.home.section", { name: label })}>{menu}</HoverMenu>;
  return (
    <section aria-label={t("nav.home.section", { name: label })} data-testid={`nav-home-${side}`}>
      {collapsed ? <Tooltip content={label} side="right"><div>{row}</div></Tooltip> : row}
      <NewFolder open={making} onOpenChange={setMaking} inside={kept ? "home:kept" : "home:reads"} />
    </section>
  );
}
