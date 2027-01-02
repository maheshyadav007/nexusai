"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import type { MailCategory, MailRule } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { useCategories, useRules } from "@/ui/client/mail";
import { Button } from "@/ui/primitives/Button";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { ExpandRow } from "@/ui/primitives/ExpandRow";
import { HeaderSearch } from "@/ui/primitives/Page";
import { Pressable } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t, tn, type StringKey } from "@/ui/strings";
import { phraseRule } from "@/ui/features/settings/RulesSettings";
import { AUTOMATED, CALENDAR, categoryHref, folderTree, type TreeRow } from "@/ui/shell/customMail";
import { EditFolder } from "@/ui/shell/EditFolder";
import { useHiddenFolders } from "@/ui/shell/hiddenFolders";
import { MailNavMenu } from "@/ui/shell/MailNavMenu";
import { NewFolder } from "@/ui/shell/NewFolder";
import { SortScreen } from "./SortScreen";

type Side = "reads" | "kept";

// Each home shows this many folders until "more" is asked for; Find shows every match.
const SHOWN = 8;
const BUILT_IN = new Set([AUTOMATED, CALENDAR]);
// Inside a folder, one step in per level, as deep as the sidebar shows.
const INDENT = ["", "pl-5", "pl-7"] as const;

/** What fills a folder, in one word: the app's own, a rule of its own, the lead agent, the
 *  senders the Senders half put there, or only what was moved in by hand. */
export function fillOf(item: MailCategory, rules: readonly MailRule[]): StringKey {
  if (BUILT_IN.has(item.name)) return "folders.how.builtIn";
  if (rules.some((rule) => rule.name === `Category: ${item.name}`)) return "folders.how.rule";
  if (item.mode === "smart") return "folders.how.agent";
  if ((item.senders_read ?? 0) + (item.senders_kept ?? 0) > 0) return "folders.how.senders";
  // Any rule filing here, not only the folder's own (a sorted sender's, one named by hand).
  if (rules.some((rule) => rule.actions.category === item.name)) return "folders.how.rule";
  return "folders.how.hand";
}

/** What fills a folder: its own rule in words, how many senders, or the one word for the rest. */
function how(item: MailCategory, rules: readonly MailRule[], agent: string): string {
  const own = rules.find((rule) => rule.name === `Category: ${item.name}`);
  if (own) return phraseRule(own);
  const senders = (item.senders_read ?? 0) + (item.senders_kept ?? 0);
  const fill = fillOf(item, rules);
  return fill === "folders.how.senders" ? tn("rules.folder.meta", senders) : t(fill, { agent });
}

/** One folder: its name opens its mail; on hover Edit shows. Right-click gives the sidebar's menu. */
function FolderRow({ row, how, hidden, fresh, onEdit }: { row: TreeRow; how: string; hidden: boolean; fresh: boolean; onEdit: () => void }) {
  const { item, depth, count } = row;
  const editable = !BUILT_IN.has(item.name);
  const href = categoryHref(item.name);
  return (
    <MailNavMenu href={href} scope={{ folder: "all", category: item.name }} category={item}>
      <li data-testid="folder-row" className={`group relative flex items-center gap-4 border-b border-line-subtle py-2 transition-colors duration-fast last:border-b-0 hover:bg-hover ${fresh ? "bg-surface-raised" : ""}`}>
        <span className={`flex min-w-0 flex-1 flex-col ${INDENT[Math.min(depth, 2)]}`}>
          <Link href={href} className={`focus-ring truncate rounded-sm text-md underline-offset-4 after:absolute after:inset-0 group-hover:underline ${hidden ? "italic text-ink-muted" : "text-ink-primary"}`}>
            {item.name}
          </Link>
          <span className="truncate text-sm text-ink-muted">{fresh ? t("folders.how.new", { how }) : how}</span>
        </span>
        {editable ? (
          <Pressable onClick={onEdit} className="focus-ring relative rounded-sm text-sm text-ink-primary underline underline-offset-4 opacity-0 transition-opacity duration-fast group-hover:opacity-100 focus-visible:opacity-100">
            {t("folders.edit")}
            <span className="sr-only">{` ${item.name}`}</span>
          </Pressable>
        ) : null}
        <span className="w-count-column shrink-0 text-right text-md tabular-nums text-ink-muted">{count.toLocaleString()}</span>
      </li>
    </MailNavMenu>
  );
}

/** One home and its folders: read by the lead agent, or kept private. */
function Home({ side, rows, searching, fresh, rules, onEdit }: { side: Side; rows: readonly TreeRow[]; searching: boolean; fresh: ReadonlySet<string>; rules: readonly MailRule[]; onEdit: (item: MailCategory) => void }) {
  const lead = useLeadName();
  const { hidden } = useHiddenFolders();
  const [all, setAll] = useState(false);
  const shown = searching || all ? rows : rows.slice(0, SHOWN);
  const rest = rows.length - shown.length;
  const title = t(side === "kept" ? "nav.home.kept" : "nav.home.inbox", { agent: lead });
  return (
    <section aria-label={title} data-testid={`folders-${side}`} className="flex flex-col gap-1">
      <h3 className="text-md font-medium text-ink-primary">{title}</h3>
      <div className="ml-5 flex flex-col">
        {shown.length ? (
          <ul className="flex flex-col">
            {shown.map((row) => <FolderRow key={row.item.name} row={row} how={how(row.item, rules, lead)} hidden={hidden.has(row.item.name)} fresh={fresh.has(row.item.name)} onEdit={() => onEdit(row.item)} />)}
          </ul>
        ) : (
          <p className="py-2 text-sm text-ink-muted">{t(searching ? "folders.none.found" : "folders.none")}</p>
        )}
        {rest > 0 ? (
          <Pressable onClick={() => setAll(true)} className="focus-ring self-start rounded-sm py-2 text-sm text-ink-secondary hover:text-ink-primary">
            {tn("folders.more", rest, { names: rows.slice(SHOWN, SHOWN + 3).map((row) => row.item.name).join(", ") })}
          </Pressable>
        ) : null}
      </div>
    </section>
  );
}

/** Every folder in one place, and who goes where: Settings › Mail › Folders and rules, which is
 *  also what "Manage folders" and the old Folders page open (2027-01-02). */
export function FoldersScreen() {
  const senders = useSearchParams().get("view") === "senders";
  const categories = useCategories();
  const rules = useRules().data?.rules ?? [];
  const [search, setSearch] = useState("");
  const [making, setMaking] = useState(false);
  const [editing, setEditing] = useState<MailCategory | null>(null);
  const [fresh, setFresh] = useState<ReadonlySet<string>>(new Set());
  const items = (categories.data?.categories ?? []).filter((item) => !item.proposed);
  const words = search.trim().toLocaleLowerCase();
  const match = (rows: readonly TreeRow[]) => (words ? rows.filter((row) => row.item.name.toLocaleLowerCase().includes(words)) : rows);
  return (
    <div className="flex flex-col gap-5">
      {categories.isError ? <ErrorState title={t("categories.error")} onRetry={() => void categories.refetch()} /> : null}
      {categories.isPending ? <Skeleton className="h-thumb-wide" /> : null}
      {categories.isSuccess ? (["reads", "kept"] as const).map((side) => <Home key={side} side={side} rows={match(folderTree(items, side === "kept"))} searching={Boolean(words)} fresh={fresh} rules={rules} onEdit={setEditing} />) : null}
      <div className="ml-5 flex items-center justify-between gap-3">
        <Button variant="quiet" size="inline" onClick={() => setMaking(true)}>{t("folders.new")}</Button>
        <HeaderSearch label={t("folders.find")} value={search} onChange={setSearch} />
      </div>
      <div className="ml-5">
        <ExpandRow key={String(senders)} variant="plain" label={t("folders.view.senders")} title={t("folders.view.senders")} defaultOpen={senders}>
          <SortScreen embedded />
        </ExpandRow>
      </div>
      <NewFolder open={making} onOpenChange={setMaking} inside="home:reads" onMade={(name) => setFresh((current) => new Set([...current, name]))} />
      {editing ? <EditFolder category={editing} open onOpenChange={(open) => { if (!open) setEditing(null); }} onRenamed={() => setEditing(null)} /> : null}
    </div>
  );
}
