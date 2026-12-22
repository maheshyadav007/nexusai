"use client";

import { useState, type ReactNode } from "react";
import type { SessionRow } from "@/ui/client/contracts.generated";
import { useDeleteSession, usePinSession, useRenameSession } from "@/ui/client/sessions";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { Input } from "@/ui/primitives/Input";
import type { MenuItem } from "@/ui/primitives/Menu";
import { useToast } from "@/ui/primitives/Toast";
import { t } from "@/ui/strings";
import { useAssistant } from "./AssistantProvider";

const FORM = "rename-chat";

/** What can be done with a chat, the same in the chat list and on the Sessions page. Only the
 *  person's own chats have it. `dialogs` goes outside the list, which may close as one opens. */
export function useChatMenu({ onDialog, onDeleted }: { onDialog?: () => void; onDeleted?: (id: string) => void } = {}): { items: (row: SessionRow) => MenuItem[]; dialogs: ReactNode } {
  const assistant = useAssistant();
  const toast = useToast();
  const pin = usePinSession();
  const rename = useRenameSession();
  const remove = useDeleteSession((id) => { assistant.leave(id); onDeleted?.(id); });
  // The row stays while the dialog fades out, so its words don't change on the way.
  const [asked, setAsked] = useState<{ row: SessionRow; what: "rename" | "delete" } | null>(null);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const failed = { onError: (error: Error) => toast({ title: error.message, tone: "danger" as const }) };
  const ask = (row: SessionRow, what: "rename" | "delete") => {
    setName(row.title);
    setAsked({ row, what });
    setOpen(true);
    onDialog?.();
  };
  const close = () => setOpen(false);
  const items = (row: SessionRow): MenuItem[] => row.own ? [
    { id: "pin", label: t(row.pinned ? "chatMenu.unpin" : "chatMenu.pin"), icon: row.pinned ? "roomUnpin" : "roomPin", onSelect: () => pin.mutate({ id: row.id, pinned: !row.pinned }, failed) },
    { id: "rename", label: t("chatMenu.rename"), icon: "edit", onSelect: () => ask(row, "rename") },
    { id: "delete", label: t("chatMenu.delete"), icon: "trash", danger: true, divider: true, onSelect: () => ask(row, "delete") },
  ] : [];
  const row = asked?.row;
  const dialogs = (
    <>
      <Dialog title={t("chatMenu.rename.title")} open={open && asked?.what === "rename"} onOpenChange={setOpen}>
        <form id={FORM} onSubmit={(event) => {
          event.preventDefault();
          if (row && name.trim()) rename.mutate({ id: row.id, title: name.trim() }, { ...failed, onSuccess: close });
        }}>
          <Input autoFocus aria-label={t("chatMenu.rename.name")} value={name} maxLength={200} onChange={(event) => setName(event.target.value)} onFocus={(event) => event.target.select()} />
        </form>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="quiet" onClick={close}>{t("chatMenu.cancel")}</Button>
          <Button type="submit" form={FORM} variant="primary" loading={rename.isPending} disabled={!name.trim()}>{t("chatMenu.rename.save")}</Button>
        </div>
      </Dialog>
      <Dialog title={t("chatMenu.delete.title", { title: row?.title ?? "" })} description={t("chatMenu.delete.body")} open={open && asked?.what === "delete"} onOpenChange={setOpen}>
        <div className="flex justify-end gap-2">
          <Button variant="quiet" onClick={close}>{t("chatMenu.cancel")}</Button>
          <Button variant="danger" loading={remove.isPending} onClick={() => row && remove.mutate(row.id, { ...failed, onSuccess: close })}>{t("chatMenu.delete")}</Button>
        </div>
      </Dialog>
    </>
  );
  return { items, dialogs };
}
