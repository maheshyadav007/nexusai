"use client";

import { useDeferredValue, useRef, useState } from "react";
import { useDocuments } from "@/ui/client/documents";
import { useSearch, useThreads } from "@/ui/client/mail";
import { ALL_ROOMS, useRooms } from "@/ui/client/messages";
import { Button } from "@/ui/primitives/Button";
import { ChoiceMark } from "@/ui/primitives/Checkbox";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { Menu } from "@/ui/primitives/Menu";
import { BareInput, RowButton } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { documentThing, mailThing, roomThing, type Attached } from "@/ui/shell/things";
import { t } from "@/ui/strings";
import type { Attaching } from "./Attaching";
import { lookOf } from "./thingLook";

type From = "mail" | "documents" | "rooms";
const TITLES = { mail: "chat.attach.mail.title", documents: "chat.attach.documents.title", rooms: "chat.attach.rooms.title" } as const;
const SEARCHES = { mail: "chat.attach.mail.search", documents: "documents.search", rooms: "messages.search" } as const;

/** What can be picked, newest first, or what the words find. */
function useThings(from: From, words: string): { things: readonly Attached[]; pending: boolean; failed: boolean } {
  const latest = useThreads("inbox", null);
  const mail = useSearch({ query: words }, from === "mail" && words !== "");
  const documents = useDocuments({ query: words }, from === "documents");
  const rooms = useRooms(ALL_ROOMS);
  const answer = { mail: words ? mail : latest, documents, rooms }[from];
  const threads = words ? (mail.data?.hits ?? []).map((hit) => hit.thread) : (latest.data?.pages ?? []).flatMap((page) => page.threads);
  const things =
    from === "mail" ? [...new Map(threads.map((thread) => [thread.id, mailThing(thread)])).values()]
    : from === "documents" ? (documents.data?.documents ?? []).filter((row) => !row.risky).map(documentThing)
    : (rooms.data?.rooms ?? []).filter((room) => room.name.toLowerCase().includes(words.toLowerCase())).map(roomThing);
  return { things, pending: answer.isPending, failed: answer.isError };
}

function Picking({ from, onDone }: { from: From; onDone: (items: readonly Attached[]) => void }) {
  const [typed, setTyped] = useState("");
  const { things, pending, failed } = useThings(from, useDeferredValue(typed.trim()));
  const [picked, setPicked] = useState<ReadonlyMap<string, Attached>>(new Map());
  const toggle = (item: Attached) =>
    setPicked((now) => {
      const next = new Map(now);
      if (!next.delete(item.ref)) next.set(item.ref, item);
      return next;
    });
  return (
    <div className="flex flex-col gap-3">
      <Input autoFocus aria-label={t(SEARCHES[from])} placeholder={t(SEARCHES[from])} value={typed} onChange={(event) => setTyped(event.target.value)} />
      <ul className="flex h-popover flex-col gap-px overflow-y-auto">
        {pending ? <li aria-busy><Skeleton className="h-6 w-full" /></li> : null}
        {failed ? <li><ErrorState title={t("search.error")} /></li> : null}
        {!pending && !failed && !things.length ? <li><EmptyState icon="search" title={t("chat.attach.none")} /></li> : null}
        {things.map((item) => {
          const { title, detail } = lookOf(item);
          const on = picked.has(item.ref);
          return (
            <li key={item.ref}>
              <RowButton data-testid="attach-row" role="checkbox" aria-checked={on} className={on ? "bg-selected" : ""} onClick={() => toggle(item)}>
                <ChoiceMark multiple checked={on} />
                <span className="min-w-0 flex-1 truncate text-md text-ink-primary">{title}</span>
                <span className="max-w-field shrink-0 truncate text-sm text-ink-muted">{detail}</span>
              </RowButton>
            </li>
          );
        })}
      </ul>
      <div className="flex justify-end">
        <Button variant="primary" disabled={!picked.size} onClick={() => onDone([...picked.values()])}>{picked.size > 1 ? t("chat.attach.pickMany", { count: picked.size }) : t("chat.attach.pick")}</Button>
      </div>
    </div>
  );
}

/** Adds to what the next message carries: files from this computer, or anything in the app. */
export function AttachMenu({ attaching }: { attaching: Attaching }) {
  const input = useRef<HTMLInputElement>(null);
  // What it was picking stays while the dialog fades out.
  const [from, setFrom] = useState<From>("mail");
  const [open, setOpen] = useState(false);
  const pick = (next: From) => () => { setFrom(next); setOpen(true); };
  return (
    <>
      <Menu
        trigger={<IconButton icon={attaching.uploading ? "loading" : "add"} label={t("chat.attach")} tooltip={false} data-testid="attach" className={`p-1 ${attaching.uploading ? "[&>svg]:animate-spin" : ""}`} />}
        items={[
          { id: "upload", label: t("chat.attach.upload"), icon: "uploaded", onSelect: () => input.current?.click() },
          { id: "mail", label: t("chat.attach.mail"), icon: "allMail", onSelect: pick("mail") },
          { id: "documents", label: t("chat.attach.documents"), icon: "documents", onSelect: pick("documents") },
          { id: "rooms", label: t("chat.attach.rooms"), icon: "chat", onSelect: pick("rooms") },
        ]}
      />
      <BareInput
        ref={input}
        data-testid="attach-input"
        type="file"
        multiple
        aria-label={t("chat.attach.upload")}
        className="sr-only"
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          event.target.value = "";
          attaching.addFiles(files);
        }}
      />
      <Dialog title={t(TITLES[from])} open={open} onOpenChange={setOpen}>
        <Picking from={from} onDone={(items) => { attaching.add(items); setOpen(false); }} />
      </Dialog>
    </>
  );
}
