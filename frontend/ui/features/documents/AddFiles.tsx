"use client";

import { useRef, useState, type DragEvent, type ReactNode } from "react";
import { ApiRequestError } from "@/ui/client/api";
import { useUpload } from "@/ui/client/documents";
import { Icon } from "@/ui/icons";
import { IconButton } from "@/ui/primitives/IconButton";
import { Presence, Rise } from "@/ui/primitives/Motion";
import { BareInput } from "@/ui/primitives/Pressable";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";

const messageOf = (error: unknown) => (error instanceof ApiRequestError ? error.detail.message : t("settings.models.error"));

interface Adding {
  id: number;
  name: string;
  error?: string;
}

/** Many files at once: each shows how it went, and one failing doesn't affect the others. */
export function useAddFiles() {
  const toast = useToast();
  const upload = useUpload();
  const counter = useRef(0);
  const [adding, setAdding] = useState<readonly Adding[]>([]);
  const finish = (id: number) => setAdding((rows) => rows.filter((row) => row.id !== id));
  const add = (files: FileList | null) => {
    for (const file of Array.from(files ?? [])) {
      const id = (counter.current += 1);
      setAdding((rows) => [...rows, { id, name: file.name }]);
      // Not mutate: its callbacks only run for the last call, and each file needs its own answer.
      upload.mutateAsync(file).then(
        (row) => {
          finish(id);
          toast({ title: t(row.duplicate ? "documents.duplicate" : "documents.added", { name: row.name }) });
        },
        (error: unknown) => setAdding((rows) => rows.map((item) => (item.id === id ? { ...item, error: messageOf(error) } : item))),
      );
    }
  };
  return { add, adding, finish };
}

/** The page's one action: picks files from this computer. */
export function AddFiles({ onAdd }: { onAdd: (files: FileList | null) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <IconButton icon="add" label={t("documents.choose")} onClick={() => input.current?.click()} />
      <BareInput
        ref={input}
        data-testid="file-input"
        type="file"
        multiple
        tabIndex={-1}
        aria-label={t("documents.choose")}
        className="sr-only"
        onChange={(event) => {
          onAdd(event.target.files);
          event.target.value = "";
        }}
      />
    </>
  );
}

/** Files dropped anywhere on the page are added; while they're held over it, the page says so. */
export function DropAnywhere({ onDrop, children }: { onDrop: (files: FileList) => void; children: ReactNode }) {
  // Counted, since moving over a row inside fires leave on the page before enter on the row.
  const depth = useRef(0);
  const [over, setOver] = useState(false);
  const files = (event: DragEvent) => event.dataTransfer.types.includes("Files");
  return (
    <div
      className="relative h-full"
      onDragEnter={(event) => {
        if (!files(event)) return;
        depth.current += 1;
        setOver(true);
      }}
      onDragOver={(event) => {
        if (files(event)) event.preventDefault();
      }}
      onDragLeave={() => {
        depth.current = Math.max(0, depth.current - 1);
        if (!depth.current) setOver(false);
      }}
      onDrop={(event) => {
        if (!files(event)) return;
        event.preventDefault();
        depth.current = 0;
        setOver(false);
        onDrop(event.dataTransfer.files);
      }}
    >
      {children}
      {over ? (
        <div data-testid="drop-here" className="pointer-events-none absolute inset-3 flex items-center justify-center rounded-lg border border-dashed border-accent-default bg-surface-sunken text-lg text-ink-primary">
          {t("documents.drop")}
        </div>
      ) : null}
    </div>
  );
}

export function AddingList({ adding, onDismiss }: { adding: readonly Adding[]; onDismiss: (id: number) => void }) {
  if (!adding.length) return null;
  return (
    <ul aria-label={t("documents.adding")} className="flex flex-col gap-1">
      <Presence>
        {adding.map((row) => (
          <Rise as="li" key={row.id} settle="position" data-testid="upload-row" className="flex items-center gap-2 rounded-md bg-surface-sunken px-3 py-1 text-sm">
            <Icon name={row.error ? "error" : "loading"} className={`h-3 w-3 shrink-0 ${row.error ? "text-status-danger" : "animate-spin text-ink-muted"}`} />
            <span className="min-w-0 flex-1 truncate text-ink-primary">{row.name}</span>
            {row.error ? <span role="alert" className="min-w-0 truncate text-status-danger">{row.error}</span> : <span className="text-ink-muted">{t("documents.addingOne")}</span>}
            {row.error ? <IconButton icon="close" label={t("documents.dismissFailed", { name: row.name })} onClick={() => onDismiss(row.id)} /> : null}
          </Rise>
        ))}
      </Presence>
    </ul>
  );
}
