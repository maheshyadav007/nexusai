"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode, type Ref } from "react";
import { ApiRequestError } from "@/ui/client/api";
import type { DocumentLook, DocumentRow } from "@/ui/client/contracts.generated";
import { documentUrl, pageUrl, useDocument, useDocumentReader, useLook, usePageText, useReadAgain } from "@/ui/client/documents";
import { useDateTime } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { AskAgent } from "@/ui/features/agent/AskAgent";
import { Fact } from "@/ui/features/agent/routines/RoutineView";
import { useOpenSource } from "@/ui/features/sources/context";
import { mailSource } from "@/ui/features/sources/kinds";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { GrowFrom, type Spot } from "@/ui/primitives/Motion";
import { PageBar } from "@/ui/primitives/Page";
import { PaperPage } from "@/ui/primitives/PaperPage";
import { Pressable } from "@/ui/primitives/Pressable";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t } from "@/ui/strings";
import { DocumentViewer } from "./DocumentViewer";
import { nameAndType } from "./fileList";
import { FromIcon, useFrom } from "./FileRow";
import { useMarks } from "./Marked";
import { useFileMenus } from "./useFileMenus";

const NO_FOLDER = "none";
// Smaller than what's drawn beside a line, so a picture this size is an icon and is shown as it is.
const DRAWN_ACROSS = 400;

/** Takes the page to where the file starts, or to the words searched for, before anything moves. */
function Arrive({ number, mark }: { number: number; mark: number | null }) {
  const here = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const page = here.current?.parentElement?.querySelector(`[data-page-number="${number}"]`);
    const box = here.current?.closest("main");
    if (!page || !box || (number === 0 && mark === null)) return;
    const { top, height } = page.getBoundingClientRect();
    const wanted = top + height * (mark ?? 0);
    // Words already on screen stay where they are.
    if (number === 0 && wanted < box.clientHeight * 0.8) return;
    box.scrollTop += wanted - box.getBoundingClientRect().top - (mark === null ? 0 : box.clientHeight * 0.4);
  }, [number, mark]);
  return <span ref={here} hidden />;
}

/** One page, drawn when it's about to be seen. */
function OnePage({ fileKey, look, number, name, words, text }: { fileKey: string; look: DocumentLook; number: number; name: string; words: string; text: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const first = look.page ?? 0;
  const [near, setNear] = useState(number === first);
  useEffect(() => {
    const node = box.current;
    if (!node || near) return;
    const watch = new IntersectionObserver((seen) => { if (seen.some((entry) => entry.isIntersecting)) setNear(true); }, { root: node.closest("main"), rootMargin: "100% 0px" });
    watch.observe(node);
    return () => watch.disconnect();
  }, [near]);
  const said = usePageText(fileKey, number, words, near && text);
  const size = look.pages[number];
  if (!size) return null;
  const version = look.version ?? "";
  return (
    <div ref={box} data-page-number={number}>
      <PaperPage
        label={t("files.page", { name, page: number + 1, total: look.pages.length })}
        ratio={size.height / size.width}
        picture={near ? pageUrl(fileKey, number, version, true) : undefined}
        soon={number === first ? pageUrl(fileKey, number, version, false) : undefined}
        marks={said.data?.marks ?? (number === first ? look.marks ?? [] : [])}
        lines={said.data?.lines ?? []}
      />
    </div>
  );
}

function Pages({ fileKey, look, name, words, from, ref }: { fileKey: string; look: DocumentLook; name: string; words: string; from: Spot | null; ref: Ref<HTMLDivElement> }) {
  const first = look.page ?? 0;
  return (
    <div data-testid="file-pages" className="flex flex-col gap-4">
      <Arrive number={first} mark={words ? look.marks?.[0]?.y ?? null : null} />
      {look.pages.map((_, number) => {
        const page = <OnePage key={number} fileKey={fileKey} look={look} number={number} name={name} words={words} text={look.kind === "pdf"} />;
        return number === first ? <GrowFrom key={number} ref={ref} from={from} className="relative z-raised">{page}</GrowFrom> : page;
      })}
    </div>
  );
}

function Sheet({ words, children, ref }: { words: string; children: ReactNode; ref?: Ref<HTMLDivElement> }) {
  const box = useRef<HTMLDivElement>(null);
  useMarks(box, words);
  return <div ref={ref}><div ref={box} className="min-w-0 rounded-md bg-surface-raised p-6 shadow-raised">{children}</div></div>;
}

function Facts({ row, move, folders }: { row: DocumentRow; move: (folder: string | null) => void; folders: readonly string[] }) {
  const from = useFrom()(row);
  const when = useDateTime();
  const sources = useOpenSource();
  const readAgain = useReadAgain();
  const source = <span className="flex min-w-0 items-center gap-2"><FromIcon row={row} /><span className="min-w-0 truncate">{from}</span></span>;
  return (
    <div className="flex flex-col gap-2">
      <dl className="flex flex-col gap-2">
        <Fact name={t("files.from")}>
          <span className="flex flex-wrap items-center gap-x-3">
            {row.thread_id ? <Pressable title={t("files.openMail")} onClick={() => sources.openFull(mailSource(row.thread_id as number))} className="min-w-0 rounded-sm transition-colors duration-fast hover:text-accent-default hover:underline">{source}</Pressable> : source}
            <time dateTime={row.date} className="tabular-nums text-ink-muted">{when(row.date)}</time>
          </span>
        </Fact>
        <Fact name={t("documents.folder")}>
          <span className="-ml-2 inline-flex max-w-full"><Select quiet label={t("documents.folder")} value={row.folder ?? NO_FOLDER} options={[{ value: NO_FOLDER, label: t("documents.noFolder") }, ...folders.map((name) => ({ value: name, label: name }))]} onChange={(value) => move(value === NO_FOLDER ? null : value)} /></span>
        </Fact>
      </dl>
      {row.status_reason && !row.risky ? (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <p data-testid="document-reason" className="text-md text-ink-muted">{row.status_reason}</p>
          <Button variant="quiet" loading={readAgain.isPending} onClick={() => readAgain.mutate(row.key)}>{t("documents.readAgain")}</Button>
        </div>
      ) : null}
    </div>
  );
}

/** A file, read: its name, where it's from, its folder, and the file itself. What it can do is on
 *  its name's right-click menu. It grows from the line it was opened from (`from`), and says where
 *  it was when it closes, so the list can take it back. */
export function FileView({ fileKey, known, path = null, words = "", from = null, folders, onBack, onClosed, onStep }: { fileKey: string | null; known?: DocumentRow | undefined; path?: string | null; words?: string; from?: Spot | null; folders: readonly string[]; onBack: () => void; onClosed?: (spot: Spot | null) => void; onStep?: (by: 1 | -1) => void }) {
  const agent = useLeadName();
  const document = useDocument(fileKey);
  const look = useLook(fileKey, words);
  const drawn = look.data && (look.data.kind === "pdf" || (look.data.kind === "image" && (look.data.pages[0]?.width ?? 0) >= DRAWN_ACROSS)) && look.data.pages.length ? look.data : null;
  const reader = useDocumentReader(fileKey ? (look.isSuccess && !drawn) || look.isError ? { key: fileKey } : {} : path ? { path } : {});
  // The line it was opened from already says most of it, so nothing on the page waits or moves.
  const row = document.data?.document ?? known;
  const menus = useFileMenus(folders, onBack);
  const paper = useRef<HTMLDivElement>(null);
  const closed = useRef(onClosed);
  useEffect(() => { closed.current = onClosed; });
  useLayoutEffect(() => () => {
    const here = paper.current?.getBoundingClientRect();
    closed.current?.(here && here.bottom > 0 && here.top < window.innerHeight ? { left: here.left, top: here.top, width: here.width } : null);
  }, []);
  useEffect(() => {
    const keys = (event: KeyboardEvent) => {
      const target = event.target as Element | null;
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || target?.closest("input, textarea, select, [contenteditable], [role=dialog], [role=menu], [role=listbox], [role=region], [role=tablist], [role=combobox]")) return;
      if (event.key === "Escape") onBack();
      else if (event.key === "ArrowRight") onStep?.(1);
      else if (event.key === "ArrowLeft") onStep?.(-1);
    };
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  }, [onBack, onStep]);

  const full = row?.name ?? reader.data?.name ?? "";
  const { name } = nameAndType(full);
  const failed = [document, reader].find((one) => one.isError)?.error;
  const url = fileKey ? documentUrl(fileKey) : reader.data?.url;
  return (
    <section data-page aria-label={name || t("documents.preview")} data-testid="file-view">
      <div className="sticky top-0 z-dock bg-surface-page"><PageBar
        title={<Pressable onClick={onBack} className="flex items-center gap-2 rounded-sm text-md text-ink-secondary transition-colors duration-fast hover:text-ink-primary"><Icon name="chevronLeft" className="h-4 w-4" />{t("files.back")}</Pressable>}
        end={full && !row?.risky ? (
          <>
            {fileKey ? <AskAgent label={t("files.menu.ask", { agent })} context={[`document:${fileKey}`]} title={full} /> : null}
            {url ? <IconButton icon="download" label={t("documents.download")} onClick={() => window.location.assign(url)} /> : null}
          </>
        ) : null}
      /></div>
      <div className="px-5 pb-7 pt-6">
        <div className="mx-auto flex w-full max-w-reading flex-col gap-5">
          <ContextMenu items={row ? menus.file(row) : []}>
            <h1 className="-mx-3 rounded-md font-serif text-title text-ink-primary transition-colors duration-fast hover:bg-hover data-[state=open]:bg-hover">
              {/* A button only for its menu: the keyboard's menu key opens what a right-click does. */}
              <Pressable aria-haspopup="menu" title={full} className="w-full cursor-default break-words rounded-md px-3 py-2 text-left">{name}</Pressable>
            </h1>
          </ContextMenu>
          {row ? <Facts row={row} folders={folders} move={(folder) => menus.move(row, folder)} /> : null}
          {row?.risky ? <p className="text-md text-status-danger">{t("documents.risky")}</p> : failed ? (
            <ErrorState title={t("documents.previewFailed")} description={failed instanceof ApiRequestError ? failed.detail.message : ""} />
          ) : (
            <div className="min-w-0 rounded-lg bg-surface-sunken p-5">
              {drawn && fileKey ? <Pages key={fileKey} ref={paper} fileKey={fileKey} look={drawn} name={name} words={words} from={from} />
                : reader.data ? <Sheet key={fileKey ?? path} words={words}><GrowFrom ref={paper} from={from}><DocumentViewer reader={reader.data} /></GrowFrom></Sheet>
                : <Skeleton className="h-popover w-full" />}
            </div>
          )}
        </div>
      </div>
      {menus.dialogs}
    </section>
  );
}
