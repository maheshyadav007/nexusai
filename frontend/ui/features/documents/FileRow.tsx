"use client";

import { memo, useRef, type DragEvent } from "react";
import type { DocumentRow } from "@/ui/client/contracts.generated";
import { useLeadName } from "@/ui/client/home";
import { useOpenSource } from "@/ui/features/sources/context";
import { mailSource } from "@/ui/features/sources/kinds";
import { Icon, type IconName } from "@/ui/icons";
import { Checkbox } from "@/ui/primitives/Checkbox";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { ListRow } from "@/ui/primitives/List";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Pressable } from "@/ui/primitives/Pressable";
import { t, type StringKey } from "@/ui/strings";
import { nameAndType } from "./fileList";
import { Marked } from "./Marked";

const FROM_ICON: Readonly<Record<string, IconName>> = { email: "fromEmail", upload: "uploaded", home: "chat" };

// Only what the person may want to act on. That a picture has no words is said where it's opened.
const PROBLEM: Readonly<Record<string, StringKey>> = { encrypted: "documents.status.encrypted", too_large: "documents.status.tooLarge", failed: "documents.status.failed" };

/** Who or where a file is from, in words. */
export function useFrom(): (row: DocumentRow) => string {
  const agent = useLeadName();
  return (row) => (row.source === "upload" ? t("files.from.upload") : row.source === "home" ? agent : row.from_name || row.sender || t("nav.documents.fromEmail"));
}

export function FromIcon({ row }: { row: DocumentRow }) {
  return <Icon name={FROM_ICON[row.source] ?? "file"} className="h-4 w-4 shrink-0" />;
}

/** Ticking files: every row shares these, so only a row that changes draws again. */
export interface FilePick {
  onTick: (row: DocumentRow, checked: boolean, shift: boolean) => void;
  onDrag: (event: DragEvent, row: DocumentRow) => void;
}

/** One file, one line: its name, who or where it's from, its type and when it came. */
export const FileRow = memo(function FileRow({ row, when, words, items, onOpen, pick, ticked, ticking }: { pick: FilePick; ticked: boolean; ticking: boolean; row: DocumentRow; when: string; words: string; items: (row: DocumentRow) => MenuItem[]; onOpen: (row: DocumentRow) => void }) {
  const from = useFrom()(row);
  const sources = useOpenSource();
  const shift = useRef(false);
  const { name, type } = nameAndType(row.name);
  const problem = row.risky ? "documents.riskyBadge" : PROBLEM[row.status ?? ""];
  const source = <><FromIcon row={row} /><span className="file-from-name min-w-0 truncate"><Marked text={from} words={words} /></span></>;
  return (
    <ContextMenu items={items(row)}>
      <ListRow
        plain
        testid="document-row"
        data-file={row.key}
        className={`file-row relative ${ticked ? "rounded-lg bg-selected" : ""}`}
        draggable
        onDragStart={(event) => pick.onDrag(event, row)}
        onOpen={() => onOpen(row)}
        title={<span title={row.name}><Marked text={name} words={words} /></span>}
        meta={row.line ? <span data-testid="document-line"><Marked text={row.line} words={words} /></span> : row.place ? <span data-testid="document-place">{row.place}</span> : null}
        trailing={
          <>
          {/* The tick box waits for the pointer (or the keyboard), so a row at rest is only its words. */}
          <span className={`absolute left-2 top-1/2 -translate-y-1/2 ${ticking ? "" : "invisible group-hover:visible group-focus-within:visible"}`} onPointerDownCapture={(event) => { shift.current = event.shiftKey; }}>
            <Checkbox label={t("files.select", { name })} hideLabel checked={ticked} onChange={(checked) => pick.onTick(row, checked, shift.current)} />
          </span>
          <span className="flex items-center gap-3 text-md text-ink-muted">
            {problem ? <span data-testid="document-status" className="text-sm font-medium text-status-warning">{t(problem)}</span> : row.status === "pending" ? <span data-testid="document-status" className="text-sm">{t("documents.status.pending")}</span> : null}
            {row.thread_id ? (
              <Pressable aria-label={`${t("files.openMail")}: ${from}`} title={t("files.openMail")} onClick={() => sources.openFull(mailSource(row.thread_id as number))} className="file-from flex min-w-0 items-center gap-2 rounded-sm text-left transition-colors duration-fast hover:text-ink-primary">{source}</Pressable>
            ) : (
              <span className="file-from flex min-w-0 items-center gap-2">{source}</span>
            )}
            <span className="file-type truncate text-sm">{type}</span>
            <time dateTime={row.date} className="w-guide text-right text-sm tabular-nums">{when}</time>
          </span>
          </>
        }
      />
    </ContextMenu>
  );
});
