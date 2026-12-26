"use client";

import { useRouter } from "next/navigation";
import { useRef, useState, type ClipboardEvent, type DragEvent } from "react";
import { ApiRequestError } from "@/ui/client/api";
import { useDocument, useReadingDocuments, useUpload } from "@/ui/client/documents";
import { useLinkPages } from "@/ui/client/sessions";
import { useOpenSource } from "@/ui/features/sources/context";
import { documentSource, mailSource } from "@/ui/features/sources/kinds";
import { Pressable } from "@/ui/primitives/Pressable";
import { ThingTile } from "@/ui/primitives/ThingTile";
import { useToast } from "@/ui/primitives/Toast";
import { canAsk, draggedThings, MOST_ATTACHED, type Attached } from "@/ui/shell/things";
import { t, type StringKey } from "@/ui/strings";
import { isMail, linksIn, lookOf, partsOf } from "./thingLook";

// What's sent folds past this, so a question isn't pushed off the screen by what went with it.
const SHOWN = 8;

/** What a box holds, and how it's changed. A saved chat keeps it on the backend, a new one in its draft. */
export interface Box {
  items: readonly Attached[];
  add: (items: readonly Attached[]) => void;
  remove: (ref: string) => void;
}

export interface Attaching extends Box {
  /** Being read or uploaded: the message waits for these. */
  reading: ReadonlySet<string>;
  waiting: boolean;
  /** Something is held over the chat, ready to be dropped. */
  over: boolean;
  uploading: boolean;
  addFiles: (files: readonly File[]) => void;
  onPaste: (event: ClipboardEvent) => void;
  /** For whatever takes a drop: the whole chat, not only its box. */
  drop: { onDragEnter: (event: DragEvent) => void; onDragOver: (event: DragEvent) => void; onDragLeave: (event: DragEvent) => void; onDrop: (event: DragEvent) => void };
}

const two = (value: number) => String(value).padStart(2, "0");
/** A pasted picture has no name of its own ("image.png"), so it gets the time. */
function named(file: File): File {
  const now = new Date();
  const when = `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())} ${two(now.getHours())}.${two(now.getMinutes())}.${two(now.getSeconds())}`;
  return file.type.startsWith("image/") && /^image\.\w+$/.test(file.name) ? new File([file], `Pasted screenshot ${when}.${file.name.split(".").pop()}`, { type: file.type }) : file;
}

/** Everything a message box does with things beside the words: tiles, drops, pastes and uploads. */
export function useAttaching({ items, add, remove }: Box): Attaching {
  const toast = useToast();
  const upload = useUpload();
  const [uploads, setUploads] = useState(0);
  const [over, setOver] = useState(false);
  const urls = items.flatMap((item) => (partsOf(item.ref)[0] === "link" ? [partsOf(item.ref)[1]] : []));
  const pages = useLinkPages(urls);
  const uploaded = items.flatMap((item) => (item.ref.startsWith("document:u:") ? [partsOf(item.ref)[1]] : []));
  const pending = useReadingDocuments(uploaded);
  const reading = new Set([...[...pending].map((key) => `document:${key}`), ...urls.flatMap((url, at) => (pages[at]?.isPending ? [`link:${url}`] : []))]);
  const titles = new Map(urls.map((url, at) => [`link:${url}`, pages[at]?.data?.title]));
  const put = (wanted: readonly Attached[]) => {
    const fresh = wanted.filter((item) => !items.some((other) => other.ref === item.ref));
    if (!fresh.length) return;
    if (items.length + fresh.length > MOST_ATTACHED) toast({ title: t("chat.attach.full", { most: MOST_ATTACHED }) });
    else add(fresh);
  };
  const latest = useRef(put);
  latest.current = put;
  const addFiles = (files: readonly File[]) => {
    if (!files.length) return;
    setUploads((count) => count + files.length);
    // All of them together, so several files go in as one change.
    void Promise.all(
      files.map(async (file): Promise<Attached | null> => {
        try {
          const row = await upload.mutateAsync(file);
          return { ref: `document:${row.key}`, label: row.name };
        } catch (error) {
          toast({ title: error instanceof ApiRequestError ? error.detail.message : t("chat.attach.failed", { name: file.name }) });
          return null;
        } finally {
          setUploads((count) => count - 1);
        }
      }),
    ).then((rows) => latest.current(rows.filter((row): row is Attached => row !== null)));
  };
  const onPaste = (event: ClipboardEvent) => {
    const text = event.clipboardData.getData("text/plain");
    const files = [...event.clipboardData.files];
    // Cells copied from a sheet bring a picture of themselves along: their words are what's wanted.
    if (files.length && (!text.trim() || files.some((file) => text.includes(file.name)))) {
      event.preventDefault();
      addFiles(files.map(named));
      return;
    }
    const links = linksIn(text);
    if (!links.length) return;
    event.preventDefault();
    put(links.map((url) => ({ ref: `link:${url}`, label: lookOf({ ref: `link:${url}`, label: url }).detail })));
  };
  const hold = (event: DragEvent) => {
    if (!canAsk(event)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    setOver(true);
  };
  return {
    items: items.map((item) => (titles.get(item.ref) ? { ...item, label: titles.get(item.ref)! } : item)),
    add: put,
    remove,
    reading,
    waiting: reading.size > 0 || uploads > 0,
    over,
    uploading: uploads > 0,
    addFiles,
    onPaste,
    drop: {
      onDragEnter: hold,
      onDragOver: hold,
      onDragLeave: (event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false); },
      onDrop: (event) => {
        setOver(false);
        if (!canAsk(event)) return;
        event.preventDefault();
        const things = draggedThings(event);
        if (things.length) put(things);
        else addFiles([...event.dataTransfer.files]);
      },
    },
  };
}

// What Posty can't read is said before it's sent. A scan or a picture isn't here: Posty looks at it.
const UNREAD: Readonly<Record<string, StringKey>> = { encrypted: "documents.status.encrypted", unsupported: "documents.status.unsupported", too_large: "documents.status.tooLarge", failed: "documents.status.failed" };

/** Opens the thing itself, over the page where it can be. */
function useOpenThing(): (item: Attached) => (() => void) | undefined {
  const sources = useOpenSource();
  const router = useRouter();
  return ({ ref }) => {
    const [kind, value] = partsOf(ref);
    if (isMail(kind)) return () => sources.open(mailSource(Number(value)));
    if (kind === "document") return () => sources.open(documentSource(value));
    if (kind === "room") return () => router.push(`/messages?room=${value}`);
    if (kind === "link") return () => void window.open(value, "_blank", "noopener,noreferrer");
    return undefined;
  };
}

function BoxTile({ item, reading, onOpen, onRemove }: { item: Attached; reading: boolean; onOpen: (() => void) | undefined; onRemove: () => void }) {
  const [kind, value] = partsOf(item.ref);
  const document = useDocument(kind === "document" ? value : null).data?.document;
  const page = useLinkPages(kind === "link" ? [value] : [])[0];
  const why = document ? (/\.heic$/i.test(document.name) ? UNREAD.unsupported : UNREAD[document.status ?? ""]) : page?.isError || page?.data?.problem ? ("chat.attach.linkFailed" as const) : undefined;
  const { look, title, detail } = lookOf(item);
  return (
    <li data-testid="context-chip" className="min-w-0">
      <ThingTile
        look={look}
        title={title}
        full={page?.data?.problem ?? item.label}
        detail={reading ? t("chat.attach.reading") : why ? <span data-testid="attached-unread" className="text-status-danger">{t(why)}</span> : detail}
        onOpen={onOpen}
        onRemove={onRemove}
        removeLabel={t("sessions.context.remove", { label: title })}
      />
    </li>
  );
}

/** What the next message carries, inside its box. */
export function AttachedTiles({ attaching }: { attaching: Attaching }) {
  const open = useOpenThing();
  if (!attaching.items.length) return null;
  return (
    <ul aria-label={t("sessions.context")} className="grid max-h-field grid-cols-2 gap-2 overflow-y-auto">
      {attaching.items.map((item) => <BoxTile key={item.ref} item={item} reading={attaching.reading.has(item.ref)} onOpen={open(item)} onRemove={() => attaching.remove(item.ref)} />)}
    </ul>
  );
}

/** What went with a message, standing with its question. */
export function SentTiles({ items }: { items: readonly Attached[] }) {
  const open = useOpenThing();
  const [all, setAll] = useState(false);
  if (!items.length) return null;
  const shown = all || items.length <= SHOWN ? items : items.slice(0, SHOWN);
  const more = items.length - shown.length;
  return (
    <div className="flex w-full max-w-dialog flex-col items-end gap-1">
      <ul aria-label={t("sessions.context")} data-testid="sent-with" className={`grid gap-2 ${items.length === 1 ? "w-1/2 grid-cols-1" : "w-full grid-cols-2"}`}>
        {shown.map((item) => {
          const { look, title, detail } = lookOf(item);
          return <li key={item.ref} data-testid="sent-thing" className="min-w-0"><ThingTile look={look} title={title} full={item.label} detail={detail} onOpen={open(item)} /></li>;
        })}
      </ul>
      {more ? <Pressable onClick={() => setAll(true)} className="rounded-sm px-1 text-sm text-ink-muted transition-colors duration-fast hover:text-ink-primary">{t("chat.attach.more", { count: more })}</Pressable> : null}
    </div>
  );
}
