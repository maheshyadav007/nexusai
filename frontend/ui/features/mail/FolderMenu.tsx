"use client";

import Link from "next/link";
import { useState, type DragEvent } from "react";
import type { MailCategory } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { useCategories } from "@/ui/client/mail";
import { Icon } from "@/ui/icons";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { ROW_SIZE } from "@/ui/primitives/rowSize";
import { carriesThreads, draggedThreads, useFileWithUndo } from "@/ui/shell/mailMoves";
import { HOME_HREF } from "@/ui/shell/HomeNav";
import { CALENDAR, categoryHref, FOLDERS_HREF, folderTree, keptFromAi } from "@/ui/shell/customMail";
import { t } from "@/ui/strings";

/** Which group a list belongs to: a home itself, or one of its folders. */
export function homeOf(folder: string, category: string | null, categories: readonly MailCategory[]): "reads" | "kept" | null {
  if (category) {
    const item = categories.find((row) => row.name === category);
    return item ? (keptFromAi(item) ? "kept" : "reads") : null;
  }
  return folder === "inbox" ? "reads" : folder === "kept" ? "kept" : null;
}

const ROW = `focus-ring flex items-center ${ROW_SIZE} rounded-md transition-colors duration-fast`;
// A folder inside another starts a step in from it.
const INDENT = ["", "pl-5", "pl-6", "pl-7"] as const;

function FolderRow({ href, name, unread, depth = 0, active, drop }: { href: string; name: string; unread: number; depth?: number; active: boolean; drop?: (event: DragEvent) => void }) {
  const [over, setOver] = useState(false);
  return (
    <li>
      <Link
        href={href}
        aria-current={active ? "page" : undefined}
        {...(drop ? {
          onDragOver: (event: DragEvent) => { if (carriesThreads(event)) { event.preventDefault(); setOver(true); } },
          onDragLeave: () => setOver(false),
          onDrop: (event: DragEvent) => { if (!carriesThreads(event)) return; event.preventDefault(); setOver(false); drop(event); },
        } : {})}
        data-drop-over={over || undefined}
        className={`${ROW} ${INDENT[Math.min(depth, INDENT.length - 1)]} text-ink-primary ${over ? "bg-selected ring-1 ring-accent-fill" : active ? "bg-selected" : "hover:bg-hover"}`}
      >
        <span className="min-w-0 flex-1 truncate">{name}</span>
        {unread ? <span className="shrink-0 text-sm tabular-nums text-ink-muted">{unread.toLocaleString()}</span> : null}
      </Link>
    </li>
  );
}

/** The mail page's name. In a home, or one of its folders, it opens the whole list of that home's
 *  folders with their counts, so none is ever cut off or behind "more" (2026-12-26, in place of the
 *  tabs). Conversations dragged over the name open it too, and can be dropped on a folder. */
export function FolderMenu({ title, folder, category }: { title: string; folder: string; category: string | null }) {
  const lead = useLeadName();
  const categories = useCategories().data?.categories ?? [];
  const file = useFileWithUndo();
  const [open, setOpen] = useState(false);
  const side = homeOf(folder, category, categories);
  const heading = "min-w-0 font-serif text-xl text-ink-primary";
  if (!side) return <h1 title={title} className={`${heading} truncate`}>{title}</h1>;
  const home = t(side === "kept" ? "nav.home.kept" : "nav.home.inbox", { agent: lead });
  const label = t("mail.tabs.label", { name: home });
  const rows = folderTree(categories, side === "kept").filter((row) => row.item.name !== CALENDAR);
  const close = () => setOpen(false);
  return (
    <h1 className={`-mx-2 ${heading}`}>
      <Popover
        size="folders"
        align="start"
        label={label}
        open={open}
        onOpenChange={setOpen}
        trigger={
          <Pressable title={title} onDragEnter={(event) => { if (carriesThreads(event)) setOpen(true); }} className="flex h-control max-w-full items-center gap-2 rounded-md px-2 transition-colors duration-fast hover:bg-hover data-[state=open]:bg-hover">
            <span className="min-w-0 truncate">{title}</span>
            <Icon name="chevronDown" className="h-3 w-3 shrink-0 text-ink-muted" />
          </Pressable>
        }
      >
        <nav aria-label={label} onClick={(event) => { if ((event.target as Element).closest("a")) close(); }}>
          <ul className="flex flex-col gap-px">
            <FolderRow href={HOME_HREF[side]} name={t("mail.tabs.all")} unread={0} active={!category} />
            {rows.map(({ item, depth, unread }) => <FolderRow key={item.name} href={categoryHref(item.name)} name={item.name} unread={unread} depth={depth} active={item.name === category} drop={(event) => { close(); file(draggedThreads(event), item.name); }} />)}
          </ul>
          <div className="mx-1 my-1 h-px bg-line-subtle" />
          <Link href={FOLDERS_HREF} className={`${ROW} text-ink-secondary hover:bg-hover hover:text-ink-primary`}>{t("nav.folders.manage")}</Link>
        </nav>
      </Popover>
    </h1>
  );
}
