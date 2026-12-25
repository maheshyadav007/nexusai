"use client";

import { useRouter } from "next/navigation";
import type { MailCategory } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { useCategories } from "@/ui/client/mail";
import { LinkTabs, type LinkTab, type TabDrop } from "@/ui/primitives/LinkTabs";
import { carriesThreads, draggedThreads, useFileWithUndo } from "@/ui/shell/mailMoves";
import { HOME_HREF } from "@/ui/shell/HomeNav";
import { ancestors, CALENDAR, categoryHref, FOLDERS_HREF, folderTree, keptFromAi } from "@/ui/shell/customMail";
import { t } from "@/ui/strings";

/** Which group a list belongs to: a home itself, or one of its folders. */
export function homeOf(folder: string, category: string | null, categories: readonly MailCategory[]): "reads" | "kept" | null {
  if (category) {
    const item = categories.find((row) => row.name === category);
    return item ? (keptFromAi(item) ? "kept" : "reads") : null;
  }
  return folder === "inbox" ? "reads" : folder === "kept" ? "kept" : null;
}

/** A home's folders and the picked folder's own, as the two rows of tabs show them. */
function useFolderTabs(folder: string, category: string | null) {
  const router = useRouter();
  const lead = useLeadName();
  const categories = useCategories().data?.categories ?? [];
  const file = useFileWithUndo();
  const side = homeOf(folder, category, categories);
  if (!side) return null;
  // A conversation dropped on a folder's tab goes into that folder; All isn't a folder.
  const folderAt = (href: string) => categories.find((item) => categoryHref(item.name) === href)?.name;
  const drop: TabDrop = { accepts: (href, event) => carriesThreads(event) && Boolean(folderAt(href)), drop: (href, event) => { const name = folderAt(href); if (name) file(draggedThreads(event), name); } };
  const kept = side === "kept";
  const top = category ? (ancestors(categories, category).at(-1) ?? category) : null;
  const tree = folderTree(categories, kept, top ? new Set([top]) : new Set()).filter((row) => row.item.name !== CALENDAR);
  const parentOf = category ? ancestors(categories, category)[0] : undefined;
  const common = { drop, more: (count: number) => t("mail.tabs.more", { count }), onPick: (href: string) => router.push(href) };
  return { side, home: t(kept ? "nav.home.kept" : "nav.home.inbox", { agent: lead }), top, tree, parentOf, common, manage: () => router.push(FOLDERS_HREF) };
}

/** The split inbox (approved 2026-12-10): a home's folders as tabs beside the page's name. All shows
 *  the whole home. */
export function FolderTabs({ folder, category }: { folder: string; category: string | null }) {
  const found = useFolderTabs(folder, category);
  if (!found) return null;
  const { side, home, top, tree, common, manage } = found;
  const tabs: LinkTab[] = [
    { href: HOME_HREF[side], label: t("mail.tabs.all"), count: 0, active: !category },
    ...tree.filter((row) => row.depth === 0).map((row) => ({ href: categoryHref(row.item.name), label: row.item.name, count: row.unread, active: row.item.name === top })),
  ];
  return (
    <div className="min-w-0 flex-1">
      <LinkTabs {...common} label={t("mail.tabs.label", { name: home })} tabs={tabs} extra={[{ id: "manage", label: t("nav.folders.manage"), onSelect: manage }]} />
    </div>
  );
}

/** A picked folder's own folders, as a second, smaller row above its list. */
export function InnerFolderTabs({ folder, category }: { folder: string; category: string | null }) {
  const found = useFolderTabs(folder, category);
  const inside = found?.tree.filter((row) => row.depth === 1) ?? [];
  if (!found?.top || !inside.length) return null;
  const { top, parentOf, common } = found;
  return (
    <div className="shrink-0 border-b border-line-subtle px-3 py-2">
      <LinkTabs
        {...common}
        size="sm"
        label={t("mail.tabs.label", { name: top })}
        tabs={[
          { href: categoryHref(top), label: t("mail.tabs.allIn", { name: top }), count: 0, active: category === top },
          ...inside.map((row) => ({ href: categoryHref(row.item.name), label: row.item.name, count: row.unread, active: row.item.name === category || row.item.name === parentOf })),
        ]}
      />
    </div>
  );
}
