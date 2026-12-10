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

/** The split inbox (approved 2026-12-10): a home's folders as tabs above its list, and a picked
 *  folder's own folders as a second, smaller row. All shows the whole home. */
export function FolderTabs({ folder, category }: { folder: string; category: string | null }) {
  const router = useRouter();
  const lead = useLeadName();
  const categories = useCategories().data?.categories ?? [];
  const file = useFileWithUndo();
  // A conversation dropped on a folder's tab goes into that folder; All isn't a folder.
  const folderAt = (href: string) => categories.find((item) => categoryHref(item.name) === href)?.name;
  const drop: TabDrop = { accepts: (href, event) => carriesThreads(event) && Boolean(folderAt(href)), drop: (href, event) => { const name = folderAt(href); if (name) file(draggedThreads(event), name); } };
  const side = homeOf(folder, category, categories);
  if (!side) return null;
  const kept = side === "kept";
  const home = t(kept ? "nav.home.kept" : "nav.home.inbox", { agent: lead });
  const top = category ? (ancestors(categories, category).at(-1) ?? category) : null;
  const tree = folderTree(categories, kept, top ? new Set([top]) : new Set()).filter((row) => row.item.name !== CALENDAR);
  const firsts = tree.filter((row) => row.depth === 0);
  const tabs: LinkTab[] = [
    { href: HOME_HREF[side], label: t("mail.tabs.all"), count: 0, active: !category },
    ...firsts.map((row) => ({ href: categoryHref(row.item.name), label: row.item.name, count: row.unread, active: row.item.name === top })),
  ];
  const inside = tree.filter((row) => row.depth === 1);
  const parentOf = category ? ancestors(categories, category)[0] : undefined;
  return (
    <div className="shrink-0 border-b border-line-subtle">
      <div className="px-3 pb-2">
        <LinkTabs
          drop={drop}
          label={t("mail.tabs.label", { name: home })}
          tabs={tabs}
          more={(count) => t("mail.tabs.more", { count })}
          extra={[{ id: "manage", label: t("nav.folders.manage"), onSelect: () => router.push(FOLDERS_HREF) }]}
          onPick={(href) => router.push(href)}
        />
      </div>
      {top && inside.length ? (
        <div className="border-t border-line-subtle bg-surface-page px-3 py-2">
          <LinkTabs
            drop={drop}
            size="sm"
            label={t("mail.tabs.label", { name: top })}
            tabs={[
              { href: categoryHref(top), label: t("mail.tabs.allIn", { name: top }), count: 0, active: category === top },
              ...inside.map((row) => ({ href: categoryHref(row.item.name), label: row.item.name, count: row.unread, active: row.item.name === category || row.item.name === parentOf })),
            ]}
            more={(count) => t("mail.tabs.more", { count })}
            onPick={(href) => router.push(href)}
          />
        </div>
      ) : null}
    </div>
  );
}
