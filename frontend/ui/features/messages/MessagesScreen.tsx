"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { AiLevel, RoomRow } from "@/ui/client/contracts.generated";
import { useShortDate } from "@/ui/client/format";
import { ALL_ROOMS, useMarkRoomRead, useOpenRoomSession, useRooms, useSetRoom } from "@/ui/client/messages";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { FullAgentScreen } from "@/ui/features/sessions/AgentScreen";
import { Avatar } from "@/ui/primitives/Avatar";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { Input } from "@/ui/primitives/Input";
import { readSpace } from "@/ui/primitives/Motion";
import { Pressable } from "@/ui/primitives/Pressable";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { t, type StringKey } from "@/ui/strings";
import light from "@/ui/theme/themes/nexus-light.json";

type Show = "all" | "unread" | "mentions";
// What the page's own width allows, whatever takes the rest of the window (the sidebar, Posty's
// pinned panel): the list beside the chat, the list folded to faces, or one at a time.
const TWO = readSpace(light.layout.mailList) + readSpace(light.layout.dock);
const RAIL = readSpace(light.layout.rail) + readSpace(light.layout.dialog);
type Fit = "two" | "rail" | "one";

function useFit(): [React.RefObject<HTMLDivElement | null>, Fit] {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(TWO);
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    const watch = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    watch.observe(element);
    return () => watch.disconnect();
  }, []);
  return [box, width >= TWO ? "two" : width >= RAIL ? "rail" : "one"];
}

const LEVELS: readonly AiLevel[] = ["off", "when_i_ask", "works_for_me"];
type MenuFor = (row: RoomRow) => MenuItem[];

/** What right-clicking a room offers: what can be set for it, and moving it to the side panel. */
function useRoomMenu(room: number, onChoose: (id: number) => void): MenuFor {
  const setRoom = useSetRoom();
  const markRead = useMarkRoomRead();
  const openRoom = useOpenRoomSession();
  const assistant = useAssistant();
  return (row) => [
    { id: "pin", label: t(row.pinned ? "rooms.unpin" : "rooms.pin"), onSelect: () => setRoom.mutate({ id: row.id, pinned: !row.pinned }) },
    { id: "read", label: t("rooms.markRead"), disabled: !row.unread, onSelect: () => markRead.mutate(row.id) },
    { id: "ai", label: t("rooms.ai"), items: LEVELS.map((level) => ({ id: level, label: t(`rooms.ai.${level}` as StringKey), checked: row.ai_level === level, onSelect: () => setRoom.mutate({ id: row.id, ai_level: level }) })) },
    {
      id: "panel",
      label: t("chat.dock"),
      divider: true,
      onSelect: () =>
        openRoom.mutate(row.id, {
          onSuccess: (found) => {
            assistant.openSession(found.session);
            assistant.setOpen(true);
            if (row.id === room) onChoose(0);
          },
        }),
    },
  ];
}

const shown = (room: RoomRow, show: Show, words: string) =>
  (show === "all" || (show === "unread" ? room.unread > 0 : (room.marks ?? []).includes("mentions_me"))) &&
  (!words || `${room.name} ${room.last_text ?? ""}`.toLowerCase().includes(words));

/** Messenger rooms beside the open room's chat, which is the same chat as anywhere: its people's
 *  messages with Posty in it, and every control a chat has (2026-12-08). */
export function MessagesScreen() {
  const params = useSearchParams();
  const router = useRouter();
  const path = usePathname();
  const room = Number(params.get("room")) || 0;
  const [box, fit] = useFit();
  const rooms = useRooms(ALL_ROOMS);
  const openRoom = useOpenRoomSession();
  const { mutate } = openRoom;
  const [session, setSession] = useState<{ room: number; id: string } | null>(null);
  useEffect(() => {
    if (room > 0 && session?.room !== room) mutate(room, { onSuccess: (found) => setSession({ room, id: found.session }) });
  }, [room, session?.room, mutate]);
  const choose = (id: number) => router.replace(id ? `${path}?room=${id}` : path);
  const menu = useRoomMenu(room, choose);

  const rows = rooms.data?.rooms ?? [];
  const chat = !room ? (
    <div className="flex h-full items-center justify-center p-6"><EmptyState icon="chat" title={t("messages.pick")} /></div>
  ) : openRoom.isError ? (
    <div className="p-6"><ErrorState title={t("rooms.error")} onRetry={() => mutate(room, { onSuccess: (found) => setSession({ room, id: found.session }) })} /></div>
  ) : session?.room === room ? (
    <FullAgentScreen key={session.id} id={session.id} onLeave={() => choose(0)} />
  ) : (
    <div aria-busy className="p-6"><Skeleton className="h-6 w-full" /></div>
  );

  const list = rooms.isError ? (
    <div className="p-4"><ErrorState title={t("rooms.error")} onRetry={() => void rooms.refetch()} /></div>
  ) : !rooms.data ? (
    <div aria-busy className="p-4"><Skeleton className="h-6 w-full" /></div>
  ) : !rows.length ? (
    <div className="p-4"><EmptyState icon="chat" title={t("rooms.empty.title")} description={t("rooms.empty.description")} /></div>
  ) : fit === "rail" ? (
    <Faces rows={rows} room={room} onChoose={choose} menu={menu} />
  ) : (
    <RoomList rows={rows} room={room} onChoose={choose} menu={menu} />
  );

  return (
    <div ref={box} data-testid="messages" data-fit={fit} className="flex h-full min-h-0">
      {fit === "one" && room ? null : (
        <section aria-label={t("nav.messages")} className={`flex min-h-0 shrink-0 flex-col overflow-hidden width-eases border-r border-line-subtle ${fit === "two" ? "w-mail-list" : fit === "rail" ? "w-rail" : "w-full"}`}>
          {list}
        </section>
      )}
      {fit === "one" && !room ? null : (
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
          {fit === "one" ? <div className="shrink-0 px-2 pt-2"><IconButton icon="chevronLeft" label={t("messages.back")} onClick={() => choose(0)} /></div> : null}
          {chat}
        </div>
      )}
    </div>
  );
}

function RoomList({ rows, room, onChoose, menu }: { rows: readonly RoomRow[]; room: number; onChoose: (id: number) => void; menu: MenuFor }) {
  const [show, setShow] = useState<Show>("all");
  const [words, setWords] = useState("");
  const when = useShortDate();
  const unread = rows.reduce((sum, row) => sum + row.unread, 0);
  const found = rows.filter((row) => shown(row, show, words.trim().toLowerCase()));
  // Its full width while the column eases open or shut, clipped rather than squeezed.
  return (
    <div className="flex min-h-0 min-w-mail-list flex-1 flex-col">
      {/* The same height and line as the room's header beside it, so the two panes line up. */}
      <header className="flex h-topbar shrink-0 items-center gap-2 border-b border-line-subtle px-4">
        <h1 className="text-lg font-medium text-ink-primary">{t("nav.messages")}</h1>
        {unread ? <span className="text-sm text-ink-muted">{t("rooms.unread", { count: unread })}</span> : null}
      </header>
      <div className="flex shrink-0 flex-col gap-3 p-4 pb-2">
        <Segmented label={t("messages.show")} hideLabel fill value={show} onChange={setShow} options={(["all", "unread", "mentions"] as const).map((value) => ({ value, label: t(`messages.show.${value}`) }))} />
        <Input type="search" aria-label={t("messages.search")} placeholder={t("messages.search")} value={words} onChange={(event) => setWords(event.target.value)} />
      </div>
      <ul className="flex min-h-0 flex-1 flex-col gap-px overflow-y-auto p-2">
        {found.map((row) => (
          <li key={row.id}>
            <ContextMenu items={menu(row)}>
            <Pressable data-testid="messages-room" aria-current={row.id === room || undefined} onClick={() => onChoose(row.id)} className={`focus-ring flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors duration-fast ${row.id === room ? "bg-selected" : "hover:bg-hover"}`}>
              <Avatar name={row.name} size="md" />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="flex items-baseline gap-2">
                  <span className={`min-w-0 flex-1 truncate text-md ${row.unread ? "font-medium text-ink-primary" : "text-ink-primary"}`}>{row.name}</span>
                  {row.last_at ? <span className="shrink-0 text-sm tabular-nums text-ink-faint">{when(row.last_at)}</span> : null}
                </span>
                <span className="flex items-center gap-2">
                  <span className={`min-w-0 flex-1 truncate text-sm ${row.unread ? "text-ink-secondary" : "text-ink-muted"}`}>{row.last_text ?? row.source_name}</span>
                  {(row.marks ?? []).includes("mentions_me") ? <span aria-label={t("rooms.tag.mentions_me")} className="shrink-0 rounded-full bg-chat-mention px-1 text-xs font-medium text-chat-mentionInk">@</span> : null}
                  {row.unread ? <span className="shrink-0 rounded-full bg-ink-primary px-1 text-xs tabular-nums text-ink-inverse">{row.unread}</span> : null}
                </span>
              </span>
            </Pressable>
            </ContextMenu>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The list folded to faces when the page is too narrow for both: unread rooms carry a dot. */
function Faces({ rows, room, onChoose, menu }: { rows: readonly RoomRow[]; room: number; onChoose: (id: number) => void; menu: MenuFor }) {
  return (
    <ul className="flex min-h-0 flex-1 flex-col items-center gap-2 overflow-y-auto py-3">
      {rows.map((row) => (
        <li key={row.id}>
          <ContextMenu items={menu(row)}>
          <Tooltip content={row.unread ? `${row.name} · ${t("rooms.unread", { count: row.unread })}` : row.name} side="right">
            <Pressable data-testid="messages-room" aria-label={row.name} aria-current={row.id === room || undefined} onClick={() => onChoose(row.id)} className={`focus-ring relative flex rounded-full p-1 ${row.id === room ? "bg-selected" : "hover:bg-hover"}`}>
              <Avatar name={row.name} size="md" />
              {row.unread ? <span aria-hidden className="absolute right-0 top-0 h-2 w-2 rounded-full bg-seal-wax" /> : null}
            </Pressable>
          </Tooltip>
          </ContextMenu>
        </li>
      ))}
    </ul>
  );
}
