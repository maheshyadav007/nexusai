"use client";

import type { DocumentRow } from "@/ui/client/contracts.generated";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { useOpenSource } from "@/ui/features/sources/context";
import { documentSource, type PreviewSource } from "@/ui/features/sources/kinds";
import { useDocumentActions } from "./DocumentPreview";
import { sizeOf } from "./sizes";
import { useRouter } from "next/navigation";
import { useRef, useState, type DragEvent, type ReactNode, useMemo } from "react";
import { ApiRequestError } from "@/ui/client/api";
import { useDocuments, useSaveFolders, useUpdateDocument, useUpload } from "@/ui/client/documents";
import { useDateTime } from "@/ui/client/format";
import { AskAgent } from "@/ui/features/agent/AskAgent";
import { MeaningNotice } from "@/ui/features/settings/LocalModelSettings";
import { Icon } from "@/ui/icons";
import { Badge } from "@/ui/primitives/Badge";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { Field } from "@/ui/primitives/Field";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { Presence, Rise } from "@/ui/primitives/Motion";
import { BareInput, Pressable } from "@/ui/primitives/Pressable";
import { Segmented } from "@/ui/primitives/Segmented";
import { Select } from "@/ui/primitives/Select";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Sortable } from "@/ui/primitives/Sortable";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { TextLink } from "@/ui/primitives/TextLink";
import { useToast } from "@/ui/primitives/Toast";
import { t, tn, type StringKey } from "@/ui/strings";
import { HomeFolderView } from "./HomeFolderView";
import { fileIcon } from "./fileKind";
import { ListGroup, ListRow, MetaDot } from "@/ui/primitives/List";
import { Page, PageToolbar, SearchField } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";

export type DocumentView = "all" | "uploaded" | "from-email" | "home";

const VIEWS: Readonly<Record<Exclude<DocumentView, "home">, { title: StringKey; source: "upload" | "email" | null }>> = {
  all: { title: "nav.documents.all", source: null },
  uploaded: { title: "nav.documents.uploaded", source: "upload" },
  "from-email": { title: "nav.documents.fromEmail", source: "email" },
};
const NO_FOLDER = "none";
const ALL_FOLDERS = "all";

const messageOf = (error: unknown) => (error instanceof ApiRequestError ? error.detail.message : t("settings.models.error"));

interface Adding {
  id: number;
  name: string;
  error?: string;
}

/** Many files at once: each shows how it went, and one failing doesn't affect the others. */
function useAddFiles() {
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
function AddFiles({ onAdd }: { onAdd: (files: FileList | null) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <Button variant="primary" onClick={() => input.current?.click()}><Icon name="add" className="h-4 w-4" />{t("documents.choose")}</Button>
      <BareInput
        ref={input}
        data-testid="file-input"
        type="file"
        multiple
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
function DropAnywhere({ onDrop, children }: { onDrop: (files: FileList) => void; children: ReactNode }) {
  // Counted, since moving over a row inside fires leave on the page before enter on the row.
  const depth = useRef(0);
  const [over, setOver] = useState(false);
  const files = (event: DragEvent) => event.dataTransfer.types.includes("Files");
  return (
    <div
      className="relative"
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

function AddingList({ adding, onDismiss }: { adding: readonly Adding[]; onDismiss: (id: number) => void }) {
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

const STATUS_LABEL: Readonly<Record<string, StringKey>> = {
  image: "documents.status.image",
  encrypted: "documents.status.encrypted",
  unsupported: "documents.status.unsupported",
  too_large: "documents.status.tooLarge",
  failed: "documents.status.failed",
  no_text: "documents.status.noText",
  empty: "documents.status.noText",
};

function StatusBadge({ status }: { status: string | undefined }) {
  if (status === "pending") {
    return (
      <span data-testid="document-status" className="flex shrink-0 items-center gap-1 text-sm text-ink-muted">
        <StatusDot tone="running" />
        {t("documents.status.pending")}
      </span>
    );
  }
  const label = status ? STATUS_LABEL[status] : undefined;
  return label ? (
    <span data-testid="document-status">
      <Badge tone={status === "failed" ? "danger" : "neutral"}>{t(label)}</Badge>
    </span>
  ) : null;
}

function Folders({ folders, current, onChoose }: { folders: readonly string[]; current: string; onChoose: (folder: string) => void }) {
  const save = useSaveFolders();
  const [name, setName] = useState("");
  const row = (value: string, label: string) => (
    <Pressable aria-current={current === value ? "true" : undefined} onClick={() => onChoose(value)} className={`focus-ring w-full truncate rounded-md px-2 py-1 text-left text-md transition-colors duration-fast ${current === value ? "bg-surface-sunken font-medium text-ink-primary" : "text-ink-secondary hover:bg-hover"}`}>
      {label}
    </Pressable>
  );
  return (
    <nav aria-label={t("documents.folders")} className="flex min-w-0 flex-col gap-3">
      {row(ALL_FOLDERS, t("documents.allFolders"))}
      <Sortable label={t("documents.folders")} items={folders.map((folder) => ({ id: folder, label: folder, content: row(folder, folder) }))} onReorder={(ids) => save.mutate(ids)} />
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const clean = name.trim();
          if (clean && !folders.includes(clean)) save.mutate([...folders, clean]);
          setName("");
        }}
      >
        <Input aria-label={t("documents.newFolder")} placeholder={t("documents.newFolder")} value={name} onChange={(event) => setName(event.target.value)} />
      </form>
    </nav>
  );
}

function ViewFilter({ view }: { view: DocumentView }) {
  const router = useRouter();
  const options: readonly { value: DocumentView; label: string }[] = [
    { value: "all", label: t("documents.view.all") },
    { value: "from-email", label: t("documents.view.email") },
    { value: "uploaded", label: t("documents.view.uploaded") },
    { value: "home", label: t("documents.view.home") },
  ];
  return <Segmented label={t("documents.view")} hideLabel value={view} options={options} onChange={(next) => router.push(`/documents/${next}`)} />;
}

export function DocumentsScreen({ view }: { view: DocumentView }) {
  if (view === "home") {
    return (
      <Page wide label={t("nav.documents")}>
        <PageHeader title={t("nav.documents")} />
        <PageToolbar filters={<ViewFilter view={view} />} />
        <HomeFolderView />
      </Page>
    );
  }
  return <Library view={view} />;
}

function LibraryRow({ document, list, onOpen, format }: { document: DocumentRow; list: readonly PreviewSource[]; onOpen: () => void; format: (value: string) => string }) {
  const actions = useDocumentActions(document, [], list);
  const status = document.risky ? <Badge tone="danger">{t("documents.riskyBadge")}</Badge> : <StatusBadge status={document.status} />;
  return (
    <ContextMenu items={actions}>
      <ListRow
        testid="document-row"
        lead={<Icon name={fileIcon(document.name)} className="h-4 w-4 text-ink-muted" />}
        title={document.name}
        meta={
          <span className="flex items-center gap-2">
            <span>{sizeOf(document.size)}</span>
            {document.place ? <><MetaDot /><span data-testid="document-place">{document.place}</span></> : null}
            {document.folder ? <><MetaDot /><span>{document.folder}</span></> : null}
            {(document.tags ?? []).map((tag) => <span key={tag} className="flex items-center gap-2"><MetaDot />{tag}</span>)}
          </span>
        }
        onOpen={onOpen}
        trailing={
          <>
            {status}
            <span className="text-sm tabular-nums text-ink-muted">{format(document.date)}</span>
          </>
        }
      />
    </ContextMenu>
  );
}

function Library({ view }: { view: Exclude<DocumentView, "home"> }) {
  const config = VIEWS[view];
  const [query, setQuery] = useState("");
  const [folder, setFolder] = useState(ALL_FOLDERS);
  const sources = useOpenSource();
  const format = useDateTime();
  const library = useDocuments({ query, ...(config.source ? { source: config.source } : {}), ...(folder === ALL_FOLDERS ? {} : { folder }) });
  const documents = library.data?.documents ?? [];
  const folders = library.data?.folders ?? [];
  const list = useMemo(() => documents.map((row) => documentSource(row.key)), [documents]);
  const files = useAddFiles();
  const canAdd = view !== "from-email";
  const body = (
    <Page wide label={t(config.title)}>
      <PageHeader title={t("nav.documents")} action={canAdd ? <AddFiles onAdd={files.add} /> : undefined} />
      <PageToolbar
        search={<SearchField label={t("documents.search")} value={query} onChange={setQuery} />}
        extra={
          <>
            <Select quiet label={t("documents.folders")} value={folder} options={[{ value: ALL_FOLDERS, label: t("documents.allFolders") }, ...folders.map((name) => ({ value: name, label: name }))]} onChange={setFolder} />
            <Dialog title={t("documents.manageFolders")} trigger={<IconButton icon="settings" label={t("documents.manageFolders")} />}>
              <Folders folders={folders} current={folder} onChoose={setFolder} />
            </Dialog>
          </>
        }
        filters={<ViewFilter view={view} />}
      />
      <AddingList adding={files.adding} onDismiss={files.finish} />
      {query.trim() ? <MeaningNotice /> : null}
      {library.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {library.isError ? <ErrorState title={t("documents.error")} onRetry={() => void library.refetch()} /> : null}
      {library.isSuccess && documents.length === 0 ? <EmptyState icon="documents" title={t(query ? "documents.none" : "documents.empty")} /> : null}
      {documents.length ? (
        <ListGroup label={t(config.title)} title={folder === ALL_FOLDERS ? t("documents.allFiles") : folder} detail={tn("documents.fileCount", documents.length)}>
          {documents.map((document) => <LibraryRow key={document.key} document={document} list={list} onOpen={() => sources.open(documentSource(document.key), list)} format={format} />)}
        </ListGroup>
      ) : null}
    </Page>
  );
  return canAdd ? <DropAnywhere onDrop={files.add}>{body}</DropAnywhere> : body;
}
