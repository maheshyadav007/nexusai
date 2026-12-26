"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent, type ReactNode } from "react";
import type { DocumentRow } from "@/ui/client/contracts.generated";
import { documentUrl, useRemoveDocument, useRemoveFolder, useRenameFolder, useSaveFolders, useUpdateDocument } from "@/ui/client/documents";
import { useLeadName } from "@/ui/client/home";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { useOpenSource } from "@/ui/features/sources/context";
import { mailSource } from "@/ui/features/sources/kinds";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { useToast } from "@/ui/primitives/Toast";
import { documentThing } from "@/ui/shell/things";
import { t, type StringKey } from "@/ui/strings";
import { nameAndType } from "./fileList";

export const ONLY: Readonly<Record<string, StringKey>> = { email: "files.only.email", upload: "files.only.upload", home: "files.only.home", none: "files.only.none" };

type Asked = { of: "new"; files?: readonly DocumentRow[] } | { of: "rename"; folder: string } | { of: "removeFolder"; folder: string } | { of: "removeFile"; file: DocumentRow };

/** What can be done with a file or a folder, as their right-click menus, the same wherever they
 *  show. Whatever can be taken back says so with Undo. */
export function useFileMenus(folders: readonly string[], onRemoved?: () => void): { file: (row: DocumentRow) => MenuItem[]; folder: (name: string) => MenuItem[]; /** The same for several ticked ones at once. */ many: (rows: readonly DocumentRow[]) => MenuItem[]; into: (rows: readonly DocumentRow[]) => MenuItem[]; move: (row: DocumentRow, folder: string | null) => void; newFolder: () => void; dialogs: ReactNode } {
  const router = useRouter();
  const toast = useToast();
  const agent = useLeadName();
  const assistant = useAssistant();
  const sources = useOpenSource();
  const update = useUpdateDocument();
  const remove = useRemoveDocument();
  const save = useSaveFolders();
  const rename = useRenameFolder();
  const removeFolder = useRemoveFolder();
  // Its words stay while the dialog fades out.
  const [asked, setAsked] = useState<Asked | null>(null);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [problem, setProblem] = useState("");

  const ask = (next: Asked) => {
    setAsked(next);
    setName(next.of === "rename" ? next.folder : "");
    setProblem("");
    setOpen(true);
  };
  const close = () => setOpen(false);
  const failed = { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };

  const move = (rows: readonly DocumentRow[], folder: string | null) => {
    const moving = rows.filter((row) => (row.folder ?? null) !== folder);
    const [first] = moving;
    if (!first) return;
    const put = (to: (row: DocumentRow) => string | null) => Promise.all(moving.map((row) => update.mutateAsync({ key: row.key, folder: to(row), tags: row.tags ?? [] })));
    const title = moving.length > 1 ? (folder ? t("files.movedMany", { count: moving.length, folder }) : t("files.unfiledMany", { count: moving.length })) : folder ? t("files.moved", { folder }) : t("files.unfiled", { folder: first.folder ?? "" });
    put(() => folder).then(() => toast({ title, action: { label: t("files.undo"), run: () => void put((row) => row.folder ?? null).catch(failed.onError) } }), failed.onError);
  };
  const into = (rows: readonly DocumentRow[]): MenuItem[] => [
    ...folders.map((folder) => ({ id: `in-${folder}`, label: folder, icon: "folder" as const, checked: rows.every((row) => row.folder === folder), onSelect: () => move(rows, folder) })),
    ...(rows.some((row) => row.folder) ? [{ id: "out", label: t("documents.noFolder"), icon: "close" as const, onSelect: () => move(rows, null) }] : []),
    { id: "new", label: t("files.menu.newFolder"), icon: "add", divider: folders.length > 0, onSelect: () => ask({ of: "new", files: rows }) },
  ];
  const asking = (rows: readonly DocumentRow[]): MenuItem[] => {
    const safe = rows.filter((row) => !row.risky);
    return safe.length ? [{ id: "ask", label: t("files.menu.ask", { agent }), icon: "chat", takesFocus: true, onSelect: () => assistant.add(safe.map(documentThing)) }] : [];
  };
  const many = (rows: readonly DocumentRow[]): MenuItem[] => [...asking(rows), { id: "move", label: t("files.menu.move"), icon: "folder", items: into(rows) }];

  const file = (row: DocumentRow): MenuItem[] => [
    ...asking([row]),
    ...(row.thread_id ? [{ id: "mail", label: t("files.menu.mail"), icon: "fromEmail" as const, onSelect: () => sources.openFull(mailSource(row.thread_id as number)) }] : []),
    { id: "move", label: t("files.menu.move"), icon: "folder", items: into([row]) },
    ...(row.risky ? [] : [{ id: "download", label: t("documents.download"), icon: "download" as const, onSelect: () => window.location.assign(documentUrl(row.key)) }]),
    { id: "only", label: t(ONLY[row.source] as StringKey, { agent }), icon: "filter", onSelect: () => router.push(`/documents/all?only=${row.source}`) },
    ...(row.source === "upload" ? [{ id: "remove", label: t("documents.remove"), icon: "trash" as const, danger: true, divider: true, onSelect: () => ask({ of: "removeFile", file: row }) }] : []),
  ];

  const swapped = (folder: string, by: 1 | -1) => {
    const next = [...folders];
    const at = next.indexOf(folder);
    [next[at], next[at + by]] = [next[at + by] as string, folder];
    save.mutate(next, failed);
  };
  const folder = (folder: string): MenuItem[] => [
    { id: "rename", label: t("files.folder.rename"), icon: "edit", onSelect: () => ask({ of: "rename", folder }) },
    ...(folders[0] === folder ? [] : [{ id: "up", label: t("files.folder.up"), icon: "moveUp" as const, onSelect: () => swapped(folder, -1) }]),
    ...(folders.at(-1) === folder ? [] : [{ id: "down", label: t("files.folder.down"), icon: "moveDown" as const, onSelect: () => swapped(folder, 1) }]),
    { id: "remove", label: t("files.folder.remove"), icon: "trash", danger: true, divider: true, onSelect: () => ask({ of: "removeFolder", folder }) },
  ];

  const done = { onSuccess: close, onError: (error: Error) => setProblem(error.message) };
  const named = (event: FormEvent) => {
    event.preventDefault();
    const clean = name.trim().replace(/\s+/g, " ");
    if (!clean || !asked) return;
    if (asked.of === "rename") {
      if (clean === asked.folder) close();
      else rename.mutate({ name: asked.folder, to: clean }, done);
    } else if (asked.of === "new") {
      const same = folders.find((folder) => folder.toLowerCase() === clean.toLowerCase());
      const finish = () => {
        close();
        if (asked.files) move(asked.files, same ?? clean);
      };
      if (same) finish();
      else save.mutate([...folders, clean], { ...done, onSuccess: finish });
    }
  };
  const naming = asked?.of === "new" || asked?.of === "rename";
  const pending = save.isPending || rename.isPending || remove.isPending || removeFolder.isPending;
  const title = !asked ? "" : asked.of === "new" ? t("files.menu.newFolder") : asked.of === "rename" ? t("files.folder.rename") : asked.of === "removeFolder" ? t("files.folder.remove.title") : t("files.remove.title");
  const dialogs = (
    <Dialog title={title} open={open} onOpenChange={setOpen}>
      {naming ? (
        <form className="flex flex-col gap-4" onSubmit={named}>
          <Field label={t("files.folder.name")} {...(problem ? { error: problem } : {})}>{({ invalid, ...control }) => <Input autoFocus invalid={invalid} value={name} maxLength={200} onChange={(event) => setName(event.target.value)} {...control} />}</Field>
          <div className="flex justify-end gap-2">
            <Button variant="quiet" onClick={close}>{t("files.cancel")}</Button>
            <Button type="submit" variant="primary" loading={pending} disabled={!name.trim()}>{t("files.save")}</Button>
          </div>
        </form>
      ) : asked ? (
        <div className="flex flex-col gap-4">
          <p className="break-words text-md text-ink-secondary">{asked.of === "removeFile" ? t("files.remove.text", { name: nameAndType(asked.file.name).name }) : t("files.folder.remove.text", { name: asked.folder })}</p>
          {problem ? <p role="alert" className="text-md text-status-danger">{problem}</p> : null}
          <div className="flex justify-end gap-2">
            <Button variant="quiet" onClick={close}>{t("files.cancel")}</Button>
            <Button
              variant="danger"
              loading={pending}
              onClick={() => (asked.of === "removeFile" ? remove.mutate(asked.file.key, { ...done, onSuccess: () => { close(); onRemoved?.(); } }) : removeFolder.mutate(asked.folder, done))}
            >
              {t(asked.of === "removeFile" ? "documents.remove" : "files.folder.remove")}
            </Button>
          </div>
        </div>
      ) : null}
    </Dialog>
  );
  return { file, folder, many, into, move: (row, to) => move([row], to), newFolder: () => ask({ of: "new" }), dialogs };
}
