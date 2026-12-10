"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import type { MailCategory, MailRule } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { useCategories, useRules } from "@/ui/client/mail";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Page, PageToolbar, SearchField } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Pressable } from "@/ui/primitives/Pressable";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t, tn, type StringKey } from "@/ui/strings";
import { AUTOMATED, CALENDAR, categoryHref, folderTree, type TreeRow } from "@/ui/shell/customMail";
import { EditFolder } from "@/ui/shell/EditFolder";
import { useHiddenFolders } from "@/ui/shell/hiddenFolders";
import { MailNavMenu } from "@/ui/shell/MailNavMenu";
import { NewFolder } from "@/ui/shell/NewFolder";
import { SortScreen } from "./SortScreen";

type View = "folders" | "senders";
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

/** One folder: its name opens its mail; on hover the row lifts and Edit takes the place of how
 *  it fills. Right-click gives the sidebar's menu for it. */
function FolderRow({ row, how, hidden, fresh, onEdit }: { row: TreeRow; how: string; hidden: boolean; fresh: boolean; onEdit: () => void }) {
  const { item, depth, count } = row;
  const editable = !BUILT_IN.has(item.name);
  const href = categoryHref(item.name);
  return (
    <MailNavMenu href={href} scope={{ folder: "all", category: item.name }} category={item}>
      <li data-testid="folder-row" className={`group relative flex items-center gap-4 rounded-md px-3 py-2 transition duration-fast hover:bg-surface-raised hover:shadow-raised focus-within:bg-surface-raised focus-within:shadow-raised ${fresh ? "bg-surface-raised ring-1 ring-accent-fill" : ""}`}>
        <Link href={href} className={`focus-ring min-w-0 flex-1 truncate rounded-sm font-serif text-lg underline-offset-4 after:absolute after:inset-0 group-hover:underline ${INDENT[Math.min(depth, 2)]} ${hidden ? "italic text-ink-muted" : depth ? "text-ink-secondary" : "text-ink-primary"}`}>
          {item.name}
        </Link>
        <span className="flex shrink-0 items-center gap-4 text-sm tabular-nums">
          {/* The label and Edit share one place, so the row never shifts. */}
          <span className="relative">
            <span className={`text-ink-muted ${editable ? "group-hover:invisible group-focus-within:invisible" : ""}`}>{fresh ? t("folders.how.new", { how }) : how}</span>
            {editable ? (
              <Pressable onClick={onEdit} className="focus-ring invisible absolute inset-y-0 right-0 rounded-sm text-ink-primary underline underline-offset-4 group-hover:visible group-focus-within:visible">
                {t("folders.edit")}
                <span className="sr-only">{` ${item.name}`}</span>
              </Pressable>
            ) : null}
          </span>
          <span className="w-count-column text-right text-md text-ink-secondary">{count.toLocaleString()}</span>
        </span>
      </li>
    </MailNavMenu>
  );
}

/** One home and its folders: Read by the lead agent in a light drawer, Kept private a shade deeper. */
function Drawer({ side, rows, total, searching, fresh, rules, onEdit }: { side: Side; rows: readonly TreeRow[]; total: number; searching: boolean; fresh: ReadonlySet<string>; rules: readonly MailRule[]; onEdit: (item: MailCategory) => void }) {
  const lead = useLeadName();
  const { hidden } = useHiddenFolders();
  const [all, setAll] = useState(false);
  const kept = side === "kept";
  const shown = searching || all ? rows : rows.slice(0, SHOWN);
  const rest = rows.length - shown.length;
  const title = t(kept ? "nav.home.kept" : "nav.home.inbox", { agent: lead });
  return (
    <section aria-label={title} data-testid={`folders-${side}`} className={`flex flex-col rounded-lg p-4 ${kept ? "bg-surface-sunken" : "bg-surface-raised shadow-raised"}`}>
      <header className="flex flex-col gap-1 px-3 pb-3">
        <div className="flex items-baseline justify-between gap-3">
          <h2 className="font-serif text-xl text-ink-primary">{title}</h2>
          <span className="text-sm tabular-nums text-ink-secondary">{total.toLocaleString()}</span>
        </div>
        <p className="text-sm text-ink-muted">{t(kept ? "folders.kept.about" : "folders.reads.about", { agent: lead })}</p>
      </header>
      {shown.length ? (
        <ul className="flex flex-col">
          {shown.map((row) => <FolderRow key={row.item.name} row={row} how={t(fillOf(row.item, rules), { agent: lead })} hidden={hidden.has(row.item.name)} fresh={fresh.has(row.item.name)} onEdit={() => onEdit(row.item)} />)}
        </ul>
      ) : (
        <p className="px-3 py-2 text-md text-ink-muted">{t(searching ? "folders.none.found" : "folders.none")}</p>
      )}
      {rest > 0 ? (
        <Pressable onClick={() => setAll(true)} className="focus-ring mt-1 self-start rounded-sm px-3 py-2 text-sm text-ink-secondary hover:text-ink-primary">
          {tn("folders.more", rest, { names: rows.slice(SHOWN, SHOWN + 3).map((row) => row.item.name).join(", ") })}
        </Pressable>
      ) : null}
    </section>
  );
}

/** Every folder in one place, and who goes where: the two halves of the Folders page. */
export function FoldersScreen() {
  const lead = useLeadName();
  const router = useRouter();
  const pathname = usePathname();
  const view: View = useSearchParams().get("view") === "senders" ? "senders" : "folders";
  const categories = useCategories();
  const rules = useRules().data?.rules ?? [];
  const [search, setSearch] = useState("");
  const [making, setMaking] = useState(false);
  const [editing, setEditing] = useState<MailCategory | null>(null);
  const [fresh, setFresh] = useState<ReadonlySet<string>>(new Set());
  const show = (next: View) => router.replace(next === "senders" ? `${pathname}?view=senders` : pathname);
  const items = (categories.data?.categories ?? []).filter((item) => !item.proposed);
  const words = search.trim().toLocaleLowerCase();
  const tree = (side: Side) => folderTree(items, side === "kept");
  const sum = (rows: readonly TreeRow[]) => rows.filter((row) => row.depth === 0).reduce((n, row) => n + row.count, 0);
  const reads = tree("reads");
  const kept = tree("kept");
  const match = (rows: readonly TreeRow[]) => (words ? rows.filter((row) => row.item.name.toLocaleLowerCase().includes(words)) : rows);
  const folders = reads.length + kept.length;
  const summary = categories.data ? tn("folders.summary", folders, { total: (sum(reads) + sum(kept)).toLocaleString(), reads: sum(reads).toLocaleString(), agent: lead }) : null;
  return (
    <Page wide label={t("folders.title")}>
      <PageHeader
        title={t("folders.title")}
        summary={view === "folders" ? summary : t("folders.senders.about")}
        action={<Segmented label={t("folders.view")} hideLabel value={view} options={[{ value: "folders", label: t("folders.view.folders") }, { value: "senders", label: t("folders.view.senders") }]} onChange={show} />}
      />
      {view === "senders" ? <SortScreen embedded onSaved={() => show("folders")} /> : (
        <>
          <PageToolbar
            search={<SearchField label={t("folders.find")} value={search} onChange={setSearch} />}
            extra={<Button variant="primary" onClick={() => setMaking(true)}><Icon name="add" />{t("folders.new")}</Button>}
          />
          {categories.isError ? <ErrorState title={t("categories.error")} onRetry={() => void categories.refetch()} /> : null}
          {categories.isPending ? <div className="grid gap-5 lg:grid-cols-2"><Skeleton className="h-thumb-wide" /><Skeleton className="h-thumb-wide" /></div> : null}
          {categories.isSuccess ? (
            <div className="grid items-start gap-5 lg:grid-cols-2">
              <Drawer side="reads" rows={match(reads)} total={sum(reads)} searching={Boolean(words)} fresh={fresh} rules={rules} onEdit={setEditing} />
              <Drawer side="kept" rows={match(kept)} total={sum(kept)} searching={Boolean(words)} fresh={fresh} rules={rules} onEdit={setEditing} />
            </div>
          ) : null}
          <p className="text-sm text-ink-muted">{t("folders.key", { agent: lead })}</p>
        </>
      )}
      <NewFolder open={making} onOpenChange={setMaking} inside="home:reads" onMade={(name) => setFresh((current) => new Set([...current, name]))} />
      {editing ? <EditFolder category={editing} open onOpenChange={(open) => { if (!open) setEditing(null); }} onRenamed={() => setEditing(null)} /> : null}
    </Page>
  );
}

