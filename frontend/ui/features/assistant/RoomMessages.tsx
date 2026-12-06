"use client";

import type { UIMessage } from "ai";
import { useEffect, useMemo, useState } from "react";
import type { AiLevel, ShownMessage } from "@/ui/client/contracts.generated";
import { useShortDate, useTimeOnly } from "@/ui/client/format";
import { useMarkRoomRead, useRoom, useSetRoom } from "@/ui/client/messages";
import { Icon } from "@/ui/icons";
import { IconButton } from "@/ui/primitives/IconButton";
import { MarkLine } from "@/ui/primitives/Divider";
import { Select } from "@/ui/primitives/Select";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { Pressable } from "@/ui/primitives/Pressable";
import { t, type StringKey } from "@/ui/strings";
import { factsOf, timeOf } from "./parts";

const LEVELS: readonly AiLevel[] = ["off", "when_i_ask", "works_for_me"];
const MARKED = ["mentions_me", "mentions_my_team", "mentions_posty", "mentions_all"] as const;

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

function When({ at }: { at: string }) {
  const time = useTimeOnly();
  const day = useShortDate();
  const today = new Date(at).toDateString() === new Date().toDateString();
  return <time dateTime={at} className="tabular-nums">{today ? time(at) : `${day(at)} ${time(at)}`}</time>;
}

/** One message from the room: the person's on the right, everyone else's on the left with their
 *  name, as in any messenger. Hovering offers to ask Posty about it. */
export function RoomBubble({ message, replyTo, agent, onAsk, named = true }: { message: ShownMessage; replyTo: ShownMessage | undefined; agent: string; onAsk: (message: ShownMessage) => void; named?: boolean }) {
  const mine = message.from_me;
  const marks = MARKED.filter((tag) => message.tags.includes(tag));
  return (
    <article data-testid="room-message" data-mine={mine || undefined} className={`group flex max-w-full flex-col gap-1 ${mine ? "items-end" : "items-start"}`}>
      {!mine && named ? <span className="px-1 text-sm text-ink-secondary">{message.sender}</span> : null}
      <div className={`flex max-w-full items-start gap-2 ${mine ? "flex-row-reverse" : ""}`}>
        <div className={`min-w-0 whitespace-pre-wrap break-words rounded-lg px-3 py-2 text-md ${mine ? "bg-surface-sunken text-ink-primary" : "border border-line-subtle bg-surface-raised text-ink-primary"}`}>
          {replyTo ? <blockquote className="mb-1 border-l-2 border-line-strong pl-2 text-sm text-ink-secondary">{t("rooms.replyTo", { name: replyTo.from_me ? t("rooms.you") : replyTo.sender })}: {replyTo.deleted ? t("rooms.deleted") : replyTo.text}</blockquote> : null}
          {message.deleted ? <span className="italic text-ink-muted">{t("rooms.deletedMessage")}</span> : message.text}
          {message.attachments.length ? (
            <span className="mt-1 flex flex-wrap gap-2 text-sm text-ink-secondary">
              {message.attachments.map((file, index) => <span key={index} className="flex items-center gap-1 rounded-sm bg-surface-sunken px-2 py-px"><Icon name="attachment" className="h-3 w-3" />{file.name || file.mime}</span>)}
            </span>
          ) : null}
        </div>
        {!message.deleted ? (
          <Tooltip content={t("rooms.askAbout", { agent })}>
            <Pressable aria-label={t("rooms.askAbout", { agent })} data-testid="room-ask" onClick={() => onAsk(message)} className="focus-ring mt-1 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-sm text-ink-muted opacity-0 transition-opacity duration-fast hover:bg-hover hover:text-ink-primary focus-visible:opacity-100 group-hover:opacity-100">
              <Icon name="chat" className="h-3 w-3" />
            </Pressable>
          </Tooltip>
        ) : null}
      </div>
      <span className="flex flex-wrap items-center gap-2 px-1 text-sm text-ink-muted">
        {marks.map((tag) => <span key={tag} data-testid="room-mark" className="text-accent-default">{t(`rooms.tag.${tag}` as StringKey)}</span>)}
        <When at={message.sent_at} />
        {message.edited_at ? <span>{t("rooms.edited")}</span> : null}
        {message.reactions.length ? <span>{message.reactions.map((reaction) => reaction.emoji).join(" ")}</span> : null}
      </span>
    </article>
  );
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

/** What asking Posty about a message puts in the box: the message as a quote. */
export function askAbout(message: ShownMessage): string {
  const who = message.from_me ? t("rooms.you") : message.sender;
  return `${message.text.split("\n").map((line) => `> ${line}`).join("\n").replace(/^> /, `> ${who}: `)}\n\n`;
}
