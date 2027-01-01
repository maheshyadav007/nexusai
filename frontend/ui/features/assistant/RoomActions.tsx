"use client";

import { useState, type ReactNode } from "react";
import type { RoomRow, ShownMessage } from "@/ui/client/contracts.generated";
import { ALL_ROOMS, useDeleteMessage, useEditMessage, useForwardMessage, useRooms, useSendToRoom } from "@/ui/client/messages";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { Pressable } from "@/ui/primitives/Pressable";
import { copyText } from "@/ui/client/browser";
import { t } from "@/ui/strings";

/** What the box is doing when it writes into the room itself, not to Posty. */
type Writing = { kind: "reply" | "edit"; message: ShownMessage };

/** The person's own actions on a room's messages: reply, forward, edit and delete, as themselves.
 *  While replying or editing, what's in the box goes to the room with no card: it's their own. */
export function useRoomActions({ room, text, setText, focus, ask, agent }: { room: RoomRow | undefined; text: string; setText: (text: string) => void; focus: () => void; ask: (message: ShownMessage) => void; agent: string }) {
  const [writing, setWriting] = useState<Writing | null>(null);
  const [forwarding, setForwarding] = useState<ShownMessage | null>(null);
  const [deleting, setDeleting] = useState<ShownMessage | null>(null);
  const send = useSendToRoom();
  const edit = useEditMessage();
  const rooms = useRooms(ALL_ROOMS).data?.rooms ?? [];
  const targets = rooms.filter((one) => one.can_send);
  // A box left over from another room writes nowhere.
  const current = writing && room ? writing : null;

  const stop = () => {
    if (current?.kind === "edit") setText("");
    setWriting(null);
    send.reset();
    edit.reset();
  };
  const submit = () => {
    if (!current || !room) return false;
    const words = text.trim();
    if (!words || send.isPending || edit.isPending) return true;
    const done = { onSuccess: () => { setText(""); setWriting(null); } };
    if (current.kind === "edit") edit.mutate({ message: current.message.id, text: words }, done);
    else send.mutate({ room: room.id, text: words, reply_to: current.message.id }, done);
    return true;
  };
  const menu = (message: ShownMessage): MenuItem[] => {
    if (message.deleted) return [];
    const own = message.from_me && !!room?.can_change;
    return [
      ...(room?.can_send ? [{ id: "reply", label: t("rooms.menu.reply"), takesFocus: true, onSelect: () => { setWriting({ kind: "reply", message }); focus(); } }] : []),
      ...(targets.length ? [{ id: "forward", label: t("rooms.menu.forward"), onSelect: () => setForwarding(message) }] : []),
      { id: "copy", label: t("menu.copy"), onSelect: () => void copyText(message.text) },
      ...(own ? [{ id: "edit", label: t("rooms.menu.edit"), takesFocus: true, onSelect: () => { setWriting({ kind: "edit", message }); setText(message.text); focus(); } }] : []),
      { id: "ask", label: t("rooms.askAbout", { agent }), takesFocus: true, onSelect: () => { setWriting(null); ask(message); } },
      ...(own ? [{ id: "delete", label: t("rooms.menu.delete"), danger: true, divider: true, onSelect: () => setDeleting(message) }] : []),
    ];
  };
  const failed = send.isError || edit.isError;
  const strip: ReactNode = current ? (
    <div data-testid="room-writing" className="flex items-center gap-2 rounded-md bg-surface-sunken px-3 py-1 text-sm text-ink-secondary">
      <span className="shrink-0">{current.kind === "edit" ? t("rooms.editing") : t("rooms.replying", { name: current.message.from_me ? t("rooms.you") : current.message.sender })}</span>
      <span className="min-w-0 flex-1 truncate text-ink-muted">{current.message.text}</span>
      <IconButton icon="close" label={t("common.close")} tooltip={false} onClick={stop} />
    </div>
  ) : null;
  const dialogs = (
    <>
      {failed ? <ErrorState title={t("rooms.sendFailed")} /> : null}
      {forwarding ? <ForwardDialog message={forwarding} targets={targets} onClose={() => setForwarding(null)} /> : null}
      {deleting ? <DeleteDialog message={deleting} onClose={() => setDeleting(null)} /> : null}
    </>
  );
  return {
    menu,
    strip,
    dialogs,
    submit,
    stop,
    writing: current?.kind ?? null,
    placeholder: current && room ? t("rooms.messageRoom", { room: room.name }) : null,
  };
}

function ForwardDialog({ message, targets, onClose }: { message: ShownMessage; targets: readonly RoomRow[]; onClose: () => void }) {
  const [to, setTo] = useState<number | null>(null);
  const [line, setLine] = useState("");
  const forward = useForwardMessage();
  return (
    <Dialog title={t("rooms.menu.forward")} open onOpenChange={(open) => { if (!open) onClose(); }}>
      <form className="flex flex-col gap-3" onSubmit={(event) => { event.preventDefault(); if (to) forward.mutate({ message: message.id, room: to, line: line.trim() }, { onSuccess: onClose }); }}>
        <p className="truncate rounded-md bg-surface-sunken px-3 py-2 text-md text-ink-secondary">{message.sender}: {message.text}</p>
        <ul aria-label={t("rooms.forward.to")} className="flex max-h-popover flex-col gap-px overflow-y-auto">
          {targets.map((room) => (
            <li key={room.id}>
              <Pressable aria-pressed={to === room.id} onClick={() => setTo(room.id)} className={`focus-ring flex min-h-control w-full items-center rounded-md px-3 text-left text-md text-ink-primary ${to === room.id ? "bg-selected" : "hover:bg-hover"}`}>
                <span className="min-w-0 truncate">{room.name}</span>
              </Pressable>
            </li>
          ))}
        </ul>
        <Input aria-label={t("rooms.forward.line")} placeholder={t("rooms.forward.line")} value={line} onChange={(event) => setLine(event.target.value)} />
        {forward.isError ? <ErrorState title={t("rooms.sendFailed")} /> : null}
        <div className="flex justify-end">
          <Button type="submit" variant="primary" disabled={!to} loading={forward.isPending}>{t("rooms.menu.forward")}</Button>
        </div>
      </form>
    </Dialog>
  );
}

function DeleteDialog({ message, onClose }: { message: ShownMessage; onClose: () => void }) {
  const remove = useDeleteMessage();
  return (
    <Dialog title={t("rooms.delete.title")} description={message.text} open onOpenChange={(open) => { if (!open) onClose(); }}>
      {remove.isError ? <ErrorState title={t("rooms.sendFailed")} /> : null}
      <div className="flex justify-end gap-2">
        <Button variant="quiet" onClick={onClose}>{t("rooms.delete.keep")}</Button>
        <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate(message.id, { onSuccess: onClose })}>{t("rooms.menu.delete")}</Button>
      </div>
    </Dialog>
  );
}
