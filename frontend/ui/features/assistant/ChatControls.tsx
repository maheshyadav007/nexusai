"use client";

import { useRef, useState } from "react";
import { ApiRequestError } from "@/ui/client/api";
import { useDocument, useDocuments, useReadingDocuments, useUpload } from "@/ui/client/documents";
import { useProviders } from "@/ui/client/models";
import { Icon } from "@/ui/icons";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { Menu } from "@/ui/primitives/Menu";
import { BareInput, Pressable, RowButton } from "@/ui/primitives/Pressable";
import { Popover } from "@/ui/primitives/Popover";
import { Segmented } from "@/ui/primitives/Segmented";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { useToast } from "@/ui/primitives/Toast";
import { t, type StringKey } from "@/ui/strings";

export interface Attached {
  ref: string;
  label: string;
}

const DOCUMENT = "document:";

/** A chat's model and how much it thinks. Empty means the default. */
export interface ModelChoice {
  model: string | null;
  effort: string | null;
}

const PROVIDER_NAMES = { chatgpt: "settings.models.provider.chatgpt", "claude-cli": "settings.models.provider.claude", gemini: "settings.models.provider.gemini", litellm: "settings.models.provider.internal" } as const;

/** Which model this chat uses, from every provider signed in (one group each), and how much it
 * thinks, in that model's provider's own words. The thinking row shows only for a model that takes it. */
export function ModelPicker({ value, onChange }: { value: ModelChoice; onChange: (choice: ModelChoice) => void }) {
  const providers = useProviders();
  const list = providers.data;
  const groups = (list?.providers ?? []).filter((row) => (row.state === "ready" || row.id === list?.default_provider) && row.models?.length);
  const models = groups.flatMap((row) => (row.models ?? []).map((model) => ({ ...model, provider: row })));
  if (!list || !models.length) return null;
  const find = (id: string | null | undefined) => models.find((model) => model.id === id);
  const current = find(value.model ?? list.default_model);
  const efforts = current?.efforts ?? [];
  const fallback = current?.provider.default_effort ?? null;
  const effort = value.effort ?? (fallback && efforts.includes(fallback) ? fallback : null);
  // A level the strings don't know yet (a new provider's) shows in its own words.
  const effortName = (level: string) => (t(`chat.effort.${level}` as StringKey) as string | undefined) ?? level;
  const defaultName = t("chat.model.default", { name: find(list.default_model)?.name ?? "" });
  // A model no longer offered still shows, so the box isn't blank.
  const model = value.model ? (find(value.model)?.name ?? value.model) : defaultName;
  const label = efforts.length && effort ? `${model} · ${effortName(effort)}` : model;
  // A level the new model doesn't take is dropped, so it never reaches a model that would refuse it.
  const pick = (id: string | null) => onChange({ model: id, effort: value.effort && (find(id ?? list.default_model)?.efforts ?? []).includes(value.effort) ? value.effort : null });
  const option = (id: string | null, name: string) => (
    <RowButton key={id ?? "default"} data-testid="model-option" aria-pressed={value.model === id} className={value.model === id ? "bg-selected" : ""} onClick={() => pick(id)}>
      <span className="min-w-0 flex-1 truncate text-md text-ink-primary">{name}</span>
      {value.model === id ? <Icon name="check" className="h-4 w-4 shrink-0 text-ink-muted" /> : null}
    </RowButton>
  );
  return (
    <div data-testid="model-picker" className="min-w-0">
      <Popover
        label={t("chat.model")}
        align="start"
        size="menu"
        trigger={
          <Pressable aria-label={t("chat.model.current", { label })} className="inline-flex max-w-full items-center gap-1 rounded-md px-2 py-1 text-sm text-ink-secondary transition-colors duration-fast hover:bg-hover hover:text-ink-primary data-[state=open]:bg-selected">
            <span className="min-w-0 truncate">{label}</span>
            <Icon name="chevronDown" className="h-3 w-3 shrink-0" />
          </Pressable>
        }
      >
        <div className="flex max-h-popover flex-col gap-1 overflow-y-auto p-1">
          {option(null, defaultName)}
          {groups.map((row) => (
            <div key={row.id} data-testid="model-group" className="flex flex-col gap-1 border-t border-line-subtle pt-1">
              <span className="px-3 pt-1 text-sm text-ink-muted">{t(PROVIDER_NAMES[row.id])}</span>
              {(row.models ?? []).map((item) => option(item.id, item.name))}
            </div>
          ))}
          {value.model && !find(value.model) ? option(value.model, value.model) : null}
          {efforts.length ? (
            <div data-testid="effort-picker" className="border-t border-line-subtle px-2 pb-1 pt-2">
              <Segmented label={t("chat.effort")} value={effort ?? undefined} options={efforts.map((level) => ({ value: level, label: effortName(level) }))} onChange={(level) => onChange({ ...value, effort: level })} />
            </div>
          ) : null}
        </div>
      </Popover>
    </div>
  );
}

function FromDocuments({ open, onOpenChange, onPick }: { open: boolean; onOpenChange: (open: boolean) => void; onPick: (item: Attached) => void }) {
  const [search, setSearch] = useState("");
  const library = useDocuments({ query: search });
  const documents = open ? (library.data?.documents ?? []) : [];
  return (
    <Dialog title={t("chat.attach.documents")} open={open} onOpenChange={onOpenChange}>
      <div className="flex flex-col gap-3">
        <Input aria-label={t("documents.search")} placeholder={t("documents.search")} value={search} onChange={(event) => setSearch(event.target.value)} />
        {library.isSuccess && !documents.length ? <EmptyState icon="documents" title={t(search ? "documents.none" : "documents.empty")} /> : null}
        <ul className="flex max-h-popover flex-col gap-px overflow-y-auto">
          {documents.map((document) => (
            <li key={document.key}>
              <RowButton data-testid="attach-document" onClick={() => onPick({ ref: `${DOCUMENT}${document.key}`, label: document.name })}>
                <Icon name={document.source === "email" ? "fromEmail" : "documents"} className="h-4 w-4 shrink-0 text-ink-muted" />
                <span className="min-w-0 truncate text-md text-ink-primary">{document.name}</span>
              </RowButton>
            </li>
          ))}
        </ul>
      </div>
    </Dialog>
  );
}

/** Adds files to what the next message carries, from this computer or from Documents. */
export function AttachMenu({ onAttach }: { onAttach: (items: readonly Attached[]) => void }) {
  const toast = useToast();
  const upload = useUpload();
  const input = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(0);
  const [picking, setPicking] = useState(false);
  const add = (files: FileList | null) => {
    const chosen = Array.from(files ?? []);
    if (input.current) input.current.value = "";
    setUploading((count) => count + chosen.length);
    // All of them together, so several files can't overwrite each other in the session's list.
    void Promise.all(
      chosen.map(async (file): Promise<Attached | null> => {
        try {
          const row = await upload.mutateAsync(file);
          return { ref: `${DOCUMENT}${row.key}`, label: row.name };
        } catch (error) {
          toast({ title: error instanceof ApiRequestError ? error.detail.message : t("chat.attach.failed", { name: file.name }) });
          return null;
        } finally {
          setUploading((count) => count - 1);
        }
      }),
    ).then((rows) => {
      const added = rows.filter((row): row is Attached => row !== null);
      if (added.length) onAttach(added);
    });
  };
  return (
    <>
      <Menu
        trigger={<IconButton icon={uploading ? "loading" : "add"} label={t("chat.attach")} tooltip={false} data-testid="attach" className={`p-1 ${uploading ? "[&>svg]:animate-spin" : ""}`} />}
        items={[
          { id: "upload", label: t("chat.attach.upload"), icon: "uploaded", onSelect: () => input.current?.click() },
          { id: "documents", label: t("chat.attach.documents"), icon: "documents", onSelect: () => setPicking(true) },
        ]}
      />
      <BareInput ref={input} data-testid="attach-input" type="file" multiple aria-label={t("chat.attach.upload")} className="sr-only" onChange={(event) => add(event.target.files)} />
      <FromDocuments
        open={picking}
        onOpenChange={setPicking}
        onPick={(item) => {
          onAttach([item]);
          setPicking(false);
        }}
      />
    </>
  );
}

const uploadsIn = (items: readonly Attached[]) => items.flatMap((item) => (item.ref.startsWith(`${DOCUMENT}u:`) ? [item.ref.slice(DOCUMENT.length)] : []));

/** Whether something attached is still being read, so the message waits for its words. */
export function useAttachedReading(items: readonly Attached[]) {
  return useReadingDocuments(uploadsIn(items));
}

// What Posty can't read is said before it's sent. A scan or a picture isn't here: Posty looks at it.
const UNREAD: Readonly<Record<string, StringKey>> = { encrypted: "documents.status.encrypted", unsupported: "documents.status.unsupported", too_large: "documents.status.tooLarge", failed: "documents.status.failed" };

function Unread({ item }: { item: Attached }) {
  const document = useDocument(item.ref.startsWith(DOCUMENT) ? item.ref.slice(DOCUMENT.length) : null).data?.document;
  const why = document && (/\.heic$/i.test(document.name) ? UNREAD.unsupported : UNREAD[document.status ?? ""]);
  return why ? <span data-testid="attached-unread" className="shrink-0 text-status-danger">{t(why)}</span> : null;
}

export function AttachedChips({ items, reading, onRemove }: { items: readonly Attached[]; reading: ReadonlySet<string>; onRemove: (ref: string) => void }) {
  if (!items.length) return null;
  return (
    <ul aria-label={t("sessions.context")} className="flex flex-wrap items-center gap-1">
      {items.map((item) => (
        <li key={item.ref} data-testid="context-chip" className="flex max-w-full items-center gap-1 rounded-md border border-line-subtle bg-surface-raised py-px pl-2 pr-1 text-sm text-ink-secondary">
          {reading.has(item.ref.slice(DOCUMENT.length)) ? <StatusDot tone="running" /> : null}
          <span className="min-w-0 truncate">{item.label}</span>
          {reading.has(item.ref.slice(DOCUMENT.length)) ? <span className="shrink-0 text-ink-muted">{t("chat.attach.reading")}</span> : <Unread item={item} />}
          <Pressable aria-label={t("sessions.context.remove", { label: item.label })} onClick={() => onRemove(item.ref)} className="rounded-sm p-px text-ink-muted transition-colors duration-fast hover:text-ink-primary">
            <Icon name="close" className="h-3 w-3" />
          </Pressable>
        </li>
      ))}
    </ul>
  );
}
