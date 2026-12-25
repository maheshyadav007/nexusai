"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { useDocuments } from "@/ui/client/documents";
import { useCategories, useMailFolders, useSearch } from "@/ui/client/mail";
import { useDocumentActions } from "@/ui/features/documents/DocumentPreview";
import { useOpenSource } from "@/ui/features/sources/context";
import { documentSource, type PreviewSource } from "@/ui/features/sources/kinds";
import { sizeOf } from "@/ui/features/documents/sizes";
import { ThreadRowView } from "@/ui/features/mail/ThreadRowView";
import { ThreadScreen } from "@/ui/features/mail/ThreadScreen";
import { MeaningNotice } from "@/ui/features/settings/LocalModelSettings";
import { Icon } from "@/ui/icons";
import { Badge } from "@/ui/primitives/Badge";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { Button } from "@/ui/primitives/Button";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Input } from "@/ui/primitives/Input";
import { Page, PageBar, PageHeader } from "@/ui/primitives/Page";
import { Pressable } from "@/ui/primitives/Pressable";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { TextLink } from "@/ui/primitives/TextLink";
import { t } from "@/ui/strings";
import type { DocumentRow } from "@/ui/client/contracts.generated";
import { rememberSearch } from "./recent";
import { datesOf, Highlight, parseQuery, SearchFilters, type Chosen, type FilterOption } from "./SearchFilters";

type Tab = "mail" | "documents";
type FileType = "pdf" | "word" | "sheet" | "slides" | "image" | "other";

const FILE_TYPES: readonly { value: FileType; label: "search.type.pdf" | "search.type.word" | "search.type.sheet" | "search.type.slides" | "search.type.image" | "search.type.other" }[] = [
  { value: "pdf", label: "search.type.pdf" },
  { value: "word", label: "search.type.word" },
  { value: "sheet", label: "search.type.sheet" },
  { value: "slides", label: "search.type.slides" },
  { value: "image", label: "search.type.image" },
  { value: "other", label: "search.type.other" },
];
const SPECIAL_ROLES: Readonly<Record<string, "nav.inbox" | "nav.sent" | "nav.drafts" | "nav.archive">> = { inbox: "nav.inbox", sent: "nav.sent", drafts: "nav.drafts", archive: "nav.archive" };
const HIDDEN_FOLDERS = new Set(["all", "trash", "junk"]);
const DOCUMENT_LIMIT = 200;
const SETTLE_MS = 250;

const FILTER_PARAM = "f";
const REMEMBER_MS = 1000;
const OPERATORS = /\b(?:to|subject|has|is|in|before|after|category):\S+/gi;

function readFilters(raw: string | null): Chosen {
  try {
    return raw ? (JSON.parse(raw) as Chosen) : {};
  } catch {
    return {};
  }
}

/** The search in the address, so going to a result and back loses nothing. */
function useSearchPlace() {
  const params = useSearchParams();
  const raw = params.get(FILTER_PARAM);
  const chosen = useMemo(() => readFilters(raw), [raw]);
  return { typed: params.get("q") ?? "", tab: (params.get("in") === "documents" ? "documents" : "mail") as Tab, chosen };
}

function placeQuery(text: string, tab: Tab, chosen: Chosen): string {
  const filters = Object.keys(chosen).length ? JSON.stringify(chosen) : null;
  return new URLSearchParams({ ...(text ? { q: text } : {}), in: tab, ...(filters ? { [FILTER_PARAM]: filters } : {}) }).toString();
}

function useMailSearch(text: string, chosen: Chosen) {
  const { words, sender } = parseQuery(text);
  const who = sender ?? chosen.sender;
  const active = Boolean(words.trim() || who);
  const search = useSearch(
    {
      query: words,
      ...(who ? { sender: who } : {}),
      ...datesOf(chosen),
      ...(chosen.attachment ? { has_attachment: true } : {}),
      ...(chosen.category ? { category: chosen.category } : {}),
      ...(chosen.folder ? { location: chosen.folder } : {}),
    },
    active,
  );
  return { search, active, words: words.replace(OPERATORS, " ").trim() };
}

function Corrected({ words }: { words: string | null | undefined }) {
  return words ? <p data-testid="search-corrected" className="text-sm text-ink-secondary">{t("search.correctedTo", { words })}</p> : null;
}

/** Nothing found: what was searched, and one click each to a looser search (no filters, no
 *  search words, the other tab). Spelling is already fixed by the search itself. */
function NoResults({ text, chosen, tab, words }: { text: string; chosen: Chosen; tab: Tab; words: string }) {
  const router = useRouter();
  const go = (q: string, where: Tab, filters: Chosen) => router.replace(`/search?${placeQuery(q, where, filters)}`);
  const plain = parseQuery(text).words.replace(OPERATORS, " ").replace(/\s+/g, " ").trim();
  const looser = [
    ...(Object.keys(chosen).length ? [{ id: "filters", label: t("search.looser.filters"), go: () => go(text, tab, {}) }] : []),
    ...(plain && plain !== text.trim() ? [{ id: "operators", label: t("search.looser.operators", { words: plain }), go: () => go(plain, tab, chosen) }] : []),
    tab === "mail" ? { id: "documents", label: t("search.looser.documents"), go: () => go(text, "documents", chosen) } : { id: "mail", label: t("search.looser.mail"), go: () => go(text, "mail", chosen) },
  ];
  return (
    <div data-testid="search-none" className="flex flex-col items-start gap-3 py-4">
      <p className="text-md text-ink-primary">{t("search.noneFor", { words: words || text.trim() })}</p>
      <div className="flex flex-wrap gap-2">{looser.map((item) => <Button key={item.id} onClick={item.go}>{item.label}</Button>)}</div>
      <p className="text-sm text-ink-muted">{t("search.looser.hint")}</p>
    </div>
  );
}

/** Kept as a recent search once it has settled with results, not every half-typed word. */
function useRememberSettled(text: string, found: boolean) {
  useEffect(() => {
    const typed = text.trim();
    if (!typed || !found) return;
    const timer = setTimeout(() => rememberSearch(typed), REMEMBER_MS);
    return () => clearTimeout(timer);
  }, [text, found]);
}

function MailResults({ text, chosen, onChange }: { text: string; chosen: Chosen; onChange: (next: Chosen) => void }) {
  const folders = useMailFolders();
  const categories = useCategories();
  const { search, active, words } = useMailSearch(text, chosen);
  const hits = search.data?.hits ?? [];
  useRememberSettled(text, hits.length > 0);
  const folderOptions: FilterOption[] = (folders.data?.folders ?? [])
    .filter((row) => !HIDDEN_FOLDERS.has(row.role))
    .map((row) => {
      const name = SPECIAL_ROLES[row.role];
      return { value: row.name, label: name ? t(name) : row.label, count: row.here ?? 0 };
    });
  const counts = new Map<string, number>();
  for (const hit of hits) if (hit.thread.category) counts.set(hit.thread.category, (counts.get(hit.thread.category) ?? 0) + 1);
  const categoryOptions: FilterOption[] = (categories.data?.categories ?? []).filter((row) => !row.proposed).map((row) => ({ value: row.name, label: row.name, ...(counts.has(row.name) ? { count: counts.get(row.name) ?? 0 } : {}) }));
  const place = placeQuery(text, "mail", chosen);
  return (
    <>
      <SearchFilters chosen={chosen} onChange={onChange} folders={folderOptions} categories={categoryOptions} withAttachment />
      {active ? <MeaningNotice /> : null}
      {!active ? <EmptyState icon="search" title={t("search.prompt")} /> : null}
      {active && search.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {search.isError ? <ErrorState title={t("search.error")} onRetry={() => void search.refetch()} /> : null}
      {active && search.isSuccess && hits.length === 0 ? <NoResults text={text} chosen={chosen} tab="mail" words={words} /> : null}
      <Corrected words={search.data?.corrected} />
      <ul aria-label={t("search.results")} className="flex flex-col gap-1">
        {hits.map((hit) => (
          <li key={hit.thread.id} data-testid="search-hit">
            <ThreadRowView thread={hit.thread} excerpt={hit.excerpt} highlight={words} href={`/search/${hit.thread.id}?${place}`} />
            {hit.matched_by === "meaning" ? (
              <div className="px-3 pb-1">
                <Badge>{t("search.byMeaning")}</Badge>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </>
  );
}

/** A result open, with the results still beside it, the way any folder keeps its list. */
export function SearchThread({ id }: { id: number }) {
  const { typed, chosen } = useSearchPlace();
  const pathname = usePathname();
  const router = useRouter();
  const [text, setText] = useState(typed);
  useEffect(() => setText(typed), [typed]);
  const { search, words } = useMailSearch(typed, chosen);
  const hits = search.data?.hits ?? [];
  const place = placeQuery(typed, "mail", chosen);
  const results = `/search?${place}`;
  return (
    <div className="mail-page flex h-full flex-col">
      <PageBar title={t("search.title")}>
        <TextLink href={results} className="min-w-0 truncate text-md">{t("search.back")}</TextLink>
      </PageBar>
    <div className="flex min-h-0 flex-1">
      <section aria-label={t("search.results")} data-reading-now className="mail-list min-h-0 shrink-0 flex-col border-line-subtle">
        <header className="flex shrink-0 flex-col gap-2 border-b border-line-subtle p-3">
          <h2 className="sr-only">{t("search.resultsFor", { words: typed })}</h2>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              router.push(`/search?${placeQuery(text.trim(), "mail", chosen)}`);
            }}
          >
            <Input type="search" aria-label={t("search.words")} value={text} onChange={(event) => setText(event.target.value)} />
          </form>
          <Corrected words={search.data?.corrected} />
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {search.isPending ? <div className="p-3"><Skeleton className="h-6 w-full" /></div> : null}
          {search.isError ? <div className="p-3"><ErrorState title={t("search.error")} onRetry={() => void search.refetch()} /></div> : null}
          <ul aria-label={t("search.resultsFor", { words: typed })}>
            {hits.map((hit) => (
              <li key={hit.thread.id} data-testid="thread-row" className="border-b border-line-subtle">
                <ThreadRowView thread={hit.thread} excerpt={hit.excerpt} highlight={words} href={`/search/${hit.thread.id}?${place}`} active={pathname === `/search/${hit.thread.id}`} />
              </li>
            ))}
          </ul>
        </div>
      </section>
      <div data-reading-now className="mail-reader min-h-0 min-w-0 flex-1 overflow-y-auto">
        <ThreadScreen key={id} id={id} folder={results} />
      </div>
    </div>
    </div>
  );
}

function DocumentHit({ row, words, list }: { row: DocumentRow; words: string; list: readonly PreviewSource[] }) {
  const sources = useOpenSource();
  const actions = useDocumentActions(row, [], list);
  return (
    <li data-testid="search-document">
      <ContextMenu items={actions}>
        <Pressable onClick={() => sources.open(documentSource(row.key), list)} className="focus-ring flex w-full items-center gap-3 rounded-md px-3 py-2 text-left transition-colors duration-fast hover:bg-hover">
          <Icon name={row.source === "email" ? "fromEmail" : "documents"} className="h-4 w-4 shrink-0 text-ink-muted" />
          <span className="min-w-0 flex-1 truncate text-md text-ink-primary"><Highlight text={row.name} words={words} /></span>
          {row.place ? <Badge>{row.place}</Badge> : null}
          <span className="shrink-0 text-sm tabular-nums text-ink-muted">{sizeOf(row.size)}</span>
        </Pressable>
      </ContextMenu>
    </li>
  );
}

function DocumentResults({ text, chosen, onChange }: { text: string; chosen: Chosen; onChange: (next: Chosen) => void }) {
  const { words, sender } = parseQuery(text);
  const who = sender ?? chosen.sender;
  const library = useDocuments({ query: words, limit: DOCUMENT_LIMIT, ...(who ? { sender: who } : {}), ...datesOf(chosen), ...(chosen.fileType ? { file_type: chosen.fileType as FileType } : {}) });
  const rows = library.data?.documents ?? [];
  const list = useMemo(() => rows.map((row) => documentSource(row.key)), [rows]);
  const types: FilterOption[] = FILE_TYPES.map((item) => ({ value: item.value, label: t(item.label) }));
  return (
    <>
      <SearchFilters chosen={chosen} onChange={onChange} fileTypes={types} />
      {words ? <MeaningNotice /> : null}
      {library.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {library.isError ? <ErrorState title={t("documents.error")} onRetry={() => void library.refetch()} /> : null}
      {library.isSuccess && !rows.length ? <NoResults text={text} chosen={chosen} tab="documents" words={text.trim()} /> : null}
      <ul aria-label={t("search.results")} className="flex flex-col gap-px">
        {rows.map((row) => <DocumentHit key={row.key} row={row} words={words} list={list} />)}
      </ul>
    </>
  );
}

export function SearchScreen() {
  const router = useRouter();
  const { typed, tab, chosen } = useSearchPlace();
  const [text, setText] = useState(typed);
  useEffect(() => setText(typed), [typed]);
  // Kept in the address as it settles, so a result opened and closed comes back to the same search.
  useEffect(() => {
    if (text === typed) return;
    const timer = setTimeout(() => router.replace(`/search?${placeQuery(text, tab, chosen)}`), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [text, typed, tab, chosen, router]);
  const place = (next: Tab) => router.replace(`/search?${placeQuery(text, next, chosen)}`);
  const setChosen = (next: Chosen) => router.replace(`/search?${placeQuery(text, tab, next)}`);
  return (
    <Page label={t("search.title")}>
      <PageHeader title={t("search.title")} views={<Segmented label={t("search.where")} hideLabel value={tab} options={[{ value: "mail", label: t("search.in.mail") }, { value: "documents", label: t("search.in.documents") }]} onChange={place} />} />
      <div className="mx-auto flex w-full max-w-reading flex-col gap-4">
      <Input autoFocus type="search" aria-label={t("search.words")} placeholder={t("search.words.hint")} value={text} onChange={(event) => setText(event.target.value)} />
      {tab === "mail" ? <MailResults text={text} chosen={chosen} onChange={setChosen} /> : <DocumentResults text={text} chosen={chosen} onChange={setChosen} />}
      </div>
    </Page>
  );
}
