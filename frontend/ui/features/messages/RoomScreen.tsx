"use client";

import { useEffect, useMemo } from "react";
import type { AiLevel, ShownMessage } from "@/ui/client/contracts.generated";
import { useShortDate, useTimeOnly } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { useMarkRoomRead, useOpenRoomSession, useRoom, useSetRoom } from "@/ui/client/messages";
import { useSession } from "@/ui/client/sessions";
import { useAgentCards } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { Markdown } from "@/ui/features/assistant/Markdown";
import { Icon } from "@/ui/icons";
import { Badge } from "@/ui/primitives/Badge";
import { Button } from "@/ui/primitives/Button";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Page, PageToolbar } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t, tn, type StringKey } from "@/ui/strings";
import { roomTimeline } from "./roomTimeline";

const LEVELS: readonly AiLevel[] = ["off", "when_i_ask", "works_for_me"];
const SHOWN_TAGS = new Set(["mentions_posty", "mentions_me", "mentions_my_team", "mentions_all"]);

function When({ at }: { at: string }) {
  const time = useTimeOnly();
  const day = useShortDate();
  const today = new Date(at).toDateString() === new Date().toDateString();
  return <span className="text-sm tabular-nums text-ink-muted">{today ? time(at) : `${day(at)} ${time(at)}`}</span>;
}

function RoomMessage({ message }: { message: ShownMessage }) {
  return (
    <li data-testid="room-message" data-number={message.number} className="flex gap-3 py-2">
      <span className="w-6 shrink-0 text-right text-sm tabular-nums text-ink-muted">{t("rooms.number", { number: message.number })}</span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="flex flex-wrap items-center gap-2">
          <span className="text-md font-medium text-ink-primary">{message.from_me ? t("rooms.you") : message.sender}</span>
          <When at={message.sent_at} />
          {message.edited_at ? <span className="text-sm text-ink-muted">{t("rooms.edited")}</span> : null}
          {message.tags.filter((tag) => SHOWN_TAGS.has(tag)).map((tag) => <Badge key={tag} tone="warning">{t(`rooms.tag.${tag}` as StringKey)}</Badge>)}
        </span>
        {message.deleted ? <p className="text-md italic text-ink-muted">{t("rooms.deleted")}</p> : <p className="whitespace-pre-wrap break-words text-md text-ink-primary">{message.text}</p>}
        {message.reactions.length ? <span className="text-sm text-ink-secondary">{message.reactions.map((reaction) => reaction.emoji).join(" ")}</span> : null}
        {message.attachments.length ? <span className="flex flex-wrap gap-2 text-sm text-ink-secondary">{message.attachments.map((file, index) => <span key={index} className="flex items-center gap-1"><Icon name="attachment" className="h-3 w-3" />{file.name || file.mime}</span>)}</span> : null}
      </div>
    </li>
  );
}

/** A room from a messenger, with the agents' turns in it (SUBAGENTS_RESEARCH_MESSAGES_PLAN C5):
 *  the room's messages in order, numbered; what the agents said, marked as only in NexusAI; the
 *  room's AI level; and asking the lead here, which opens the room's chat. */
export function RoomScreen({ id }: { id: number }) {
  const room = useRoom(id);
  const assistant = useAssistant();
  const lead = useLeadName();
  const handle = useAgentCards().data?.cards.find((card) => card.default)?.handle ?? "";
  const open = useOpenRoomSession();
  const setRoom = useSetRoom();
  const markRead = useMarkRoomRead();
  const session = open.data?.session ?? "";
  const chat = useSession(session);
  const shown = room.data?.room;
  const unread = shown?.unread ?? 0;
  // Its chat with the lead exists once opened, so the agents' turns can show among the messages.
  useEffect(() => {
    if (id > 0) open.mutate(id);
    // Once per room.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);
  useEffect(() => {
    if (unread) markRead.mutate(id);
    // Read once it's shown; new ones mark it unread again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, unread]);
  const items = useMemo(() => roomTimeline(room.data?.messages ?? [], session && chat.data ? chat.data.messages : []), [room.data, chat.data, session]);
  const level = shown?.ai_level ?? "off";
  return (
    <Page label={shown?.name ?? t("nav.room")}>
      <PageHeader
        title={shown?.name ?? t("nav.room")}
        summary={shown ? [t("rooms.source", { source: shown.source_name }), tn("messages.count", shown.messages)].join(" · ") : undefined}
        action={
          <span className="flex items-center gap-2">
            {shown ? <IconButton icon={shown.pinned ? "unpin" : "pin"} label={t(shown.pinned ? "rooms.unpin" : "rooms.pin")} onClick={() => setRoom.mutate({ id, pinned: !shown.pinned })} /> : null}
            <Button variant="primary" disabled={!session} onClick={() => assistant.openSession(session)}><Icon name="chat" className="h-4 w-4" />{t("rooms.ask", { agent: lead })}</Button>
          </span>
        }
      />
      {shown ? (
        <PageToolbar
          filters={<Segmented label={t("rooms.ai")} value={level} onChange={(value) => setRoom.mutate({ id, ai_level: value })} options={LEVELS.map((value) => ({ value, label: t(`rooms.ai.${value}` as StringKey) }))} />}
        />
      ) : null}
      {shown ? <p className="text-sm text-ink-secondary">{t(`rooms.ai.hint.${level}` as StringKey, { agent: lead, handle })}</p> : null}
      {room.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {room.isError ? <ErrorState title={t("rooms.error")} onRetry={() => void room.refetch()} /> : null}
      {room.isSuccess && !items.length ? <EmptyState icon="chat" title={t("rooms.empty.title")} description={t("rooms.empty.description")} /> : null}
      <ol aria-label={shown?.name ?? t("nav.room")} data-testid="room-timeline" className="flex flex-col">
        {items.map((item) =>
          item.kind === "message" ? (
            <RoomMessage key={`m-${item.message.id}`} message={item.message} />
          ) : (
            <li key={`a-${item.id}`} data-testid="room-agent-turn" className="flex gap-3 rounded-md bg-surface-sunken px-2 py-2">
              <span className="w-6 shrink-0" />
              <div className="flex min-w-0 flex-1 flex-col gap-1">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="text-md font-medium text-ink-primary">{item.who === "you" ? t("rooms.you") : lead}</span>
                  <Badge>{t("rooms.agentOnly")}</Badge>
                </span>
                {item.who === "agent" ? <Markdown text={item.text} /> : <p className="whitespace-pre-wrap break-words text-md text-ink-primary">{item.text}</p>}
              </div>
            </li>
          ),
        )}
      </ol>
    </Page>
  );
}
