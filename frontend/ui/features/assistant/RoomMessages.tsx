"use client";

import type { UIMessage } from "ai";
import { useEffect, useMemo, useState } from "react";
import type { AiLevel, ShownMessage } from "@/ui/client/contracts.generated";
import { useMarkRoomRead, useRoom, useSetRoom } from "@/ui/client/messages";
import { Avatar } from "@/ui/primitives/Avatar";
import { IconButton } from "@/ui/primitives/IconButton";
import { MarkLine } from "@/ui/primitives/Divider";
import { Select } from "@/ui/primitives/Select";
import { t, type StringKey } from "@/ui/strings";
import { useAssistant } from "./AssistantProvider";
import { factsOf, timeOf } from "./parts";

const LEVELS: readonly AiLevel[] = ["off", "when_i_ask", "works_for_me"];

/** A room's chat shows the room itself: its messages from the messenger, read where they stopped
 *  being read, with Posty's turns among them in time order. Opening it marks the room read. */
export function useRoomLines(room: number) {
  const view = useRoom(room);
  const markRead = useMarkRoomRead();
  const messages = useMemo(() => view.data?.messages ?? [], [view.data]);
  // Where "New" goes is decided once, when the room opens, before it's marked read.
  const [firstNew, setFirstNew] = useState<number | null | undefined>(undefined);
  useEffect(() => {
    if (firstNew !== undefined || !view.data) return;
    setFirstNew(view.data.messages.find((message) => !message.seen && !message.from_me && !message.deleted)?.id ?? null);
  }, [view.data, firstNew]);
  const unread = view.data?.room.unread ?? 0;
  const { mutate: read } = markRead;
  useEffect(() => {
    if (room > 0 && unread) read(room);
  }, [room, unread, read]);
  return { view, messages, firstNew: firstNew ?? null };
}

/** For each chat message, the room's messages that came before it; and those after the last. A
 *  turn a tag in the room started is that room message already, so its words aren't shown twice;
 *  an answer takes the time of the ask before it. */
export function placeRoomMessages(roomMessages: readonly ShownMessage[], chat: readonly UIMessage[]) {
  const before = new Map<number, ShownMessage[]>();
  let next = 0;
  let last = "";
  chat.forEach((message, index) => {
    const at = timeOf(message) ?? last;
    if (message.role === "user") last = at || last;
    const placed: ShownMessage[] = [];
    while (next < roomMessages.length && at && roomMessages[next]!.sent_at <= at) placed.push(roomMessages[next++]!);
    if (placed.length) before.set(index, placed);
  });
  return { before, after: roomMessages.slice(next) };
}

export function startedInRoom(message: UIMessage): boolean {
  return message.role === "user" && factsOf(message).origin === "room";
}

/** A room's message in the shape the chat shows any message in: a reply is its quote, a deleted
 *  one says so. */
export function roomAsChat(message: ShownMessage, replyTo: ShownMessage | undefined): UIMessage {
  const quote = replyTo
    ? `> ${replyTo.from_me ? t("rooms.you") : replyTo.sender}: ${(replyTo.deleted ? t("rooms.deleted") : replyTo.text).split("\n").join("\n> ")}\n\n`
    : "";
  const files = message.attachments.map((file) => t("rooms.file", { name: file.name || file.mime || "" })).join("\n");
  const words = message.deleted ? t("rooms.deletedMessage") : [message.text, files].filter(Boolean).join("\n");
  return { id: `room-${message.id}`, role: "user", parts: [{ type: "text", text: `${quote}${words}` }], metadata: { time: message.sent_at } } as UIMessage;
}

export function NewLine() {
  return (
    <div data-testid="room-new">
      <MarkLine icon="moveDown" label={t("rooms.new")} />
    </div>
  );
}

/** Where the room is from, and its AI level, at the top of its chat. */
export function RoomBar({ room }: { room: number }) {
  const view = useRoom(room);
  const setRoom = useSetRoom();
  const shown = view.data?.room;
  if (!shown) return null;
  return (
    <div data-testid="room-bar" className="flex items-center gap-2 border-b border-line-subtle px-4 py-2 text-sm text-ink-muted">
      <span className="min-w-0 flex-1 truncate">{t("rooms.source", { source: shown.source_name })}</span>
      <Select quiet label={t("rooms.ai")} value={shown.ai_level} onChange={(value) => setRoom.mutate({ id: room, ai_level: value as AiLevel })} options={LEVELS.map((value) => ({ value, label: t("rooms.ai.chip", { level: t(`rooms.ai.${value}` as StringKey) }) }))} />
      <IconButton icon={shown.pinned ? "unpin" : "pin"} label={t(shown.pinned ? "rooms.unpin" : "rooms.pin")} onClick={() => setRoom.mutate({ id: room, pinned: !shown.pinned })} />
    </div>
  );
}

/** A room's chat on a page of its own (Messages): one row across the pane, the room and what can be
 *  set for it, nothing about it as a session (2026-12-08). onLeave: the page lets go of the room
 *  once it moves to the side panel. */
export function RoomHeader({ room, session, onLeave }: { room: number; session: string; onLeave?: () => void }) {
  const view = useRoom(room);
  const setRoom = useSetRoom();
  const assistant = useAssistant();
  const shown = view.data?.room;
  return (
    <header data-testid="room-header" className="flex h-topbar shrink-0 items-center gap-3 border-b border-line-subtle px-4">
      {shown ? <Avatar name={shown.name} size="md" /> : null}
      <h1 className="min-w-0 flex-1 truncate text-lg font-medium text-ink-primary">{shown?.name}</h1>
      {shown ? (
        <>
          <Select quiet label={t("rooms.ai")} value={shown.ai_level} onChange={(value) => setRoom.mutate({ id: room, ai_level: value as AiLevel })} options={LEVELS.map((value) => ({ value, label: t("rooms.ai.chip", { level: t(`rooms.ai.${value}` as StringKey) }) }))} />
          <IconButton icon={shown.pinned ? "unpin" : "pin"} label={t(shown.pinned ? "rooms.unpin" : "rooms.pin")} onClick={() => setRoom.mutate({ id: room, pinned: !shown.pinned })} />
        </>
      ) : null}
      <IconButton icon="panels" label={t("chat.dock")} onClick={() => { assistant.openSession(session); assistant.setOpen(true); onLeave?.(); }} />
    </header>
  );
}

/** What asking Posty about a message puts in the box: the message as a quote. */
export function askAbout(message: ShownMessage): string {
  const who = message.from_me ? t("rooms.you") : message.sender;
  return `${message.text.split("\n").map((line) => `> ${line}`).join("\n").replace(/^> /, `> ${who}: `)}\n\n`;
}
