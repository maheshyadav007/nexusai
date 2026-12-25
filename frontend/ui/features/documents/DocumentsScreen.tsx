"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { DocumentRow, ListDocuments } from "@/ui/client/contracts.generated";
import { useNow } from "@/ui/client/clock";
import { useFiles } from "@/ui/client/documents";
import { useRecentDate } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { MeaningNotice } from "@/ui/features/settings/LocalModelSettings";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import type { MenuItem } from "@/ui/primitives/menuItems";
import type { Spot } from "@/ui/primitives/Motion";
import { HeaderSearch, PageBar, PageBody } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Pressable } from "@/ui/primitives/Pressable";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextLink } from "@/ui/primitives/TextLink";
import { t, tn, type StringKey } from "@/ui/strings";
import { AddFiles, AddingList, DropAnywhere, useAddFiles } from "./AddFiles";
import { sectionsOf } from "./fileList";
import { FileRow } from "./FileRow";
import { FileSectionBox } from "./FileSectionBox";
import { FileView } from "./FileView";
import { FolderSections } from "./FolderSections";
import { HomeFolderView } from "./HomeFolderView";
import { PageBeside, useLine } from "./PageBeside";
import { ONLY, useFileMenus } from "./useFileMenus";

const AT_ONCE = 200;
const MOST = 5000;
// A long month shows its newest, the rest behind one line.
const FIRST = 8;
const TYPING_MS = 150;

/** The words, once typing has paused. Cleared, they go at once. */
function useSettled(value: string): string {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), value ? TYPING_MS : 0);
    return () => window.clearTimeout(timer);
  }, [value]);
  return value ? settled : "";
}

/** Puts the page where it should be before what follows it measures itself. */
function ScrollTo({ open, top }: { open: boolean; top: { current: number } }) {
  const before = useRef(false);
  useLayoutEffect(() => {
    if (open === before.current) return;
    before.current = open;
    // The list's own: an opened file has another, which starts at its top.
    const page = document.querySelector("[data-page-body]");
    if (page && !open) page.scrollTop = top.current;
  }, [open, top]);
  return null;
}

/** The Home folder as it is on disk, one link away from Folders. */
export function HomeScreen() {
  return (
    <div data-page className="page-frame">
      <PageBar title={<TextLink href="/documents/all?view=folders" className="inline-flex items-center gap-2 text-md text-ink-secondary no-underline hover:text-ink-primary"><Icon name="chevronLeft" className="h-4 w-4" />{t("files.back")}</TextLink>}>
        <h1 className="font-serif text-xl text-ink-primary">{t("documents.view.home")}</h1>
      </PageBar>
      <PageBody><div className="px-5 pb-7 pt-5"><div className="mx-auto w-full max-w-reading"><HomeFolderView /></div></div></PageBody>
    </div>
  );
}

/** Every file from mail, uploads and Posty, newest first or by folder. A file opens in place, and
 *  going back finds the list as it was. */
export function DocumentsScreen() {
  const router = useRouter();
  const params = useSearchParams();
  const open = params.get("open");
  const only = params.get("only");
  const view = params.get("view") === "folders" ? "folders" : "recent";
  const agent = useLeadName();
  const [typed, setTyped] = useState("");
  const words = useSettled(typed.trim());
  const [limit, setLimit] = useState(AT_ONCE);
  const input: ListDocuments = { query: words, limit, ...(only === "none" ? { filed: false } : only && only in ONLY ? { source: only as "email" | "upload" | "home" } : {}) };
  const library = useFiles(input);
  // The words the lines on screen answer: a new search shows once it has its answer.
  const [found, setFound] = useState(words);
  if (!library.isPlaceholderData && found !== words) setFound(words);
  const rows = useMemo(() => library.data?.documents ?? [], [library.data]);
  const total = library.data?.total ?? rows.length;
  const folders = library.data?.folders ?? [];
  const files = useAddFiles();
  const byFolder = view === "folders" && !found;
  const menus = useFileMenus(folders);
  const { line, handlers } = useLine();
  const now = useNow();
  const sections = useMemo(() => sectionsOf(rows, now), [rows, now]);

  // Where the page stood, and where the file was seen, so opening and going back look like one thing moving.
  const top = useRef(0);
  const beside = useRef<HTMLDivElement>(null);
  const [from, setFrom] = useState<Spot | null>(null);
  const [back, setBack] = useState<Spot | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const last = useRef<string | null>(null);

  const go = useCallback((changes: Record<string, string | null>, how: "push" | "replace" = "push") => {
    const next = new URLSearchParams(window.location.search);
    for (const [name, value] of Object.entries(changes)) {
      if (value === null) next.delete(name);
      else next.set(name, value);
    }
    router[how](`/documents/all${next.size ? `?${next}` : ""}`, { scroll: false });
  }, [router]);

  const openFile = useCallback((row: DocumentRow) => {
    const page = beside.current?.getBoundingClientRect();
    setFrom(page?.width ? { left: page.left, top: page.top, width: page.width } : null);
    top.current = document.querySelector("[data-page-body]")?.scrollTop ?? 0;
    go({ open: row.key });
  }, [go]);
  const close = useCallback(() => go({ open: null }), [go]);
  // The lines as they stand on the page, which is the order the arrow keys follow.
  const step = useCallback((by: 1 | -1) => {
    const keys = [...(list.current?.querySelectorAll<HTMLElement>("[data-file]") ?? [])].map((row) => row.dataset.file ?? "");
    const next = keys[keys.indexOf(last.current ?? "") + by];
    if (!next || !keys.includes(last.current ?? "")) return;
    setFrom(null);
    go({ open: next }, "replace");
  }, [go]);
  useLayoutEffect(() => {
    if (open) last.current = open;
    else if (last.current) {
      list.current?.querySelector<HTMLElement>(`[data-file="${CSS.escape(last.current)}"] button`)?.focus({ preventScroll: true });
      last.current = null;
    }
  }, [open]);
  const settled = useCallback(() => setBack(null), []);

  // The rows only draw again when what they show changes, not with every move of the pointer.
  const itemsNow = useRef(menus.file);
  useLayoutEffect(() => { itemsNow.current = menus.file; });
  const known = folders.join("\n");
  // eslint-disable-next-line react-hooks/exhaustive-deps -- the menus change with the folders, and only then
  const items = useCallback((row: DocumentRow): MenuItem[] => itemsNow.current(row), [known, agent]);
  const when = useRecentDate();
  const fileRow = (row: DocumentRow) => <FileRow key={row.key} row={row} when={when(row.date)} words={found} items={items} onOpen={openFile} />;

  const more = rows.length < total && limit < MOST;
  const month = (date: Date) => new Intl.DateTimeFormat(undefined, { month: "long", ...(date.getFullYear() === new Date(now).getFullYear() ? {} : { year: "numeric" }) }).format(date);
  const body = (
    <section data-page aria-label={t("nav.documents")} className="page-frame">
      <PageHeader
        title={t("nav.documents")}
        views={<Segmented label={t("files.show")} hideLabel value={view} options={[{ value: "recent", label: t("files.recent") }, { value: "folders", label: t("files.folders") }]} onChange={(next) => { setTyped(""); go({ view: next === "folders" ? next : null, only: null }); }} />}
        action={
          <>
            <HeaderSearch label={t("documents.search")} placeholder={t("files.find")} value={typed} onChange={(value) => { setTyped(value); setLimit(AT_ONCE); }} />
            <AddFiles onAdd={files.add} />
          </>
        }
      />
      <PageBody><div className="files px-5 pb-7 pt-5">
        <div className="mx-auto flex w-full max-w-reading flex-col gap-5">
          {only && only in ONLY && !byFolder ? (
            <Pressable title={t("files.only.clear")} aria-label={`${t(ONLY[only] as StringKey, { agent })}. ${t("files.only.clear")}`} onClick={() => go({ only: null })} className="flex h-control items-center gap-2 self-start rounded-md bg-selected px-3 text-md text-ink-primary">
              {t(ONLY[only] as StringKey, { agent })}
              <Icon name="close" className="h-3 w-3" />
            </Pressable>
          ) : null}
          <AddingList adding={files.adding} onDismiss={files.finish} />
          {found ? <MeaningNotice /> : null}
          {/* The page of the line being looked at stands beside this, in the margin. */}
          <div ref={list} data-testid="file-list" className="relative flex flex-col gap-5" {...handlers}>
            {byFolder ? <FolderSections items={menus.folder} row={fileRow} onNew={menus.newFolder} onUnfiled={() => go({ view: null, only: "none" })} /> : (
              <>
                {library.isPending ? <><Skeleton className="h-6 w-full" /><Skeleton className="h-6 w-full" /><Skeleton className="h-6 w-full" /></> : null}
                {library.isError ? <ErrorState title={t("documents.error")} onRetry={() => void library.refetch()} /> : null}
                {library.isSuccess && !rows.length ? (found || only ? <EmptyState icon="search" title={t("documents.none")} /> : <EmptyState icon="documents" title={t("files.empty")} description={t("files.empty.text")} />) : null}
                {found && rows.length ? <FileSectionBox title={tn("files.found", total)} rows={rows} first={rows.length}>{fileRow}</FileSectionBox> : null}
                {found ? null : sections.map((section, index) => (
                  <FileSectionBox
                    key={section.id}
                    title={section.month ? month(section.month) : t(section.id === "today" ? "files.section.today" : "files.section.week")}
                    rows={section.rows}
                    // The last month may go on past what's loaded, so it has no honest count to fold behind.
                    first={section.id === "today" || section.id === "week" || limit > AT_ONCE || (more && index === sections.length - 1) ? section.rows.length : FIRST}
                  >
                    {fileRow}
                  </FileSectionBox>
                ))}
                {more ? <div className="px-3"><Button variant="quiet" loading={library.isPlaceholderData} onClick={() => setLimit(Math.min(limit + AT_ONCE, MOST))}>{t("files.more")}</Button></div> : null}
              </>
            )}
            {open ? null : <PageBeside ref={beside} line={line} words={found} from={back} onShown={settled} />}
          </div>
        </div>
      </div></PageBody>
      {menus.dialogs}
    </section>
  );
  return (
    <>
      <ScrollTo open={Boolean(open)} top={top} />
      {/* The list stays as it was behind an open file: its search, its place and what was unfolded. */}
      <div hidden={Boolean(open)} className="h-full"><DropAnywhere onDrop={files.add}>{body}</DropAnywhere></div>
      {open ? <FileView key={open} fileKey={open} known={rows.find((row) => row.key === open)} words={found} from={from} folders={folders} onBack={close} onClosed={setBack} onStep={step} /> : null}
    </>
  );
}
