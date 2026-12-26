"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { RoomPostyRules, RoomRow } from "@/ui/client/contracts.generated";
import { usePermissionModes } from "@/ui/client/sessions";
import { useShortDate } from "@/ui/client/format";
import { useLeadName } from "@/ui/client/home";
import { ALL_ROOMS, useMarkRoomRead, useOpenRoomSession, useRoomSessions, useRooms, useSetRoom } from "@/ui/client/messages";
import { usePinTodos, useTodoPins } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { RoomConversation } from "./RoomConversation";
import { Icon } from "@/ui/icons";
import { roomIcon } from "@/ui/features/messages/roomIcon";
import { LiveDot } from "@/ui/primitives/LiveDot";
import { Avatar } from "@/ui/primitives/Avatar";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import type { MenuItem } from "@/ui/primitives/menuItems";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { IconButton } from "@/ui/primitives/IconButton";
import { readSpace } from "@/ui/primitives/Motion";
import { HeaderSearch, PageHeader } from "@/ui/primitives/Page";
import { Pressable } from "@/ui/primitives/Pressable";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Tooltip } from "@/ui/primitives/Tooltip";
import { dragThings, roomThing } from "@/ui/shell/things";
import { t } from "@/ui/strings";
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

type MenuFor = (row: RoomRow) => MenuItem[];

/** What right-clicking a room offers: what can be set for it, and moving it to the side panel. */
function useRoomMenu(room: number, onChoose: (id: number) => void): MenuFor {
  const setRoom = useSetRoom();
  const catalog = usePermissionModes();
  const router = useRouter();
  const agent = useLeadName();
  const markRead = useMarkRoomRead();
  const openRoom = useOpenRoomSession();
  const assistant = useAssistant();
  const pins = useTodoPins().data?.pins ?? [];
  const pinTodos = usePinTodos();
  return (row) => {
    const rules = row.posty;
    const presets = catalog.data?.modes ?? [];
    const disabled = setRoom.isPending || !rules || !catalog.data;
    const modeName = (id: string | undefined) => presets.find((mode) => mode.id === id)?.name;
    const save = (change: Partial<RoomPostyRules>) => setRoom.mutate({ id: row.id, posty: { ...rules!, ...change } });
    const modes = (field: "direct_mode" | "behalf_mode") => presets.map((mode) => ({ id: `${field}-${mode.id}`, label: mode.name, checked: rules?.[field] === mode.id, disabled, onSelect: () => save({ [field]: mode.id }) }));
    return [
    { id: "ask", label: t("files.menu.ask", { agent }), takesFocus: true, onSelect: () => assistant.add([roomThing(row)]) },
    { id: "pin", label: t(row.pinned ? "rooms.unpin" : "rooms.pin"), onSelect: () => setRoom.mutate({ id: row.id, pinned: !row.pinned }) },
    { id: "pin-todos", label: t(pins.some((pin) => pin.room === row.id) ? "todo.unpin.room" : "todo.pin.room"), onSelect: () => pinTodos.mutate({ room: row.id, pinned: !pins.some((pin) => pin.room === row.id) }) },
    { id: "read", label: t("rooms.markRead"), disabled: !row.unread, onSelect: () => markRead.mutate(row.id) },
    { id: "posty", label: agent, items: [
      { id: "off", label: t("rooms.ai.off"), checked: !rules?.on_posty && !rules?.on_me, disabled, onSelect: () => save({ on_posty: false, on_me: false }) },
      { id: "on_posty", label: t("rooms.posty.direct", { agent }), checked: !!rules?.on_posty, disabled, hint: modeName(rules?.direct_mode), onSelect: () => save({ on_posty: !rules?.on_posty }) },
      { id: "on_me", label: t("rooms.posty.behalf"), checked: !!rules?.on_me, disabled, hint: modeName(rules?.behalf_mode), onSelect: () => save({ on_me: !rules?.on_me }) },
      { id: "direct_mode", label: t("rooms.posty.directMode"), divider: true, items: modes("direct_mode") },
      { id: "behalf_mode", label: t("rooms.posty.behalfMode"), items: modes("behalf_mode") },
      ...(row.can_send ? [{ id: "send", label: t("rooms.posty.sendToRoom"), items: [
        { id: "send-default", label: t("rooms.posty.sendDefault"), checked: !row.reply_custom, ...(row.reply_custom ? {} : { hint: t(row.reply_where === "source" ? "rooms.posty.sendOn" : "rooms.posty.sendOff") }), disabled: setRoom.isPending, onSelect: () => setRoom.mutate({ id: row.id, reset: ["reply_where"] }) },
        { id: "send-on", label: t("rooms.posty.sendOn"), checked: row.reply_custom && row.reply_where === "source", disabled: setRoom.isPending, onSelect: () => setRoom.mutate({ id: row.id, reply_where: "source" }) },
        { id: "send-off", label: t("rooms.posty.sendOff"), checked: row.reply_custom && row.reply_where === "nexusai", disabled: setRoom.isPending, onSelect: () => setRoom.mutate({ id: row.id, reply_where: "nexusai" }) },
      ] }] : row.read_only ? [{ id: "send", label: t("rooms.posty.sendToRoom"), hint: t("rooms.readOnly.cantPost"), disabled: true }] : []),
      ...(row.posty_custom ? [{ id: "use_defaults", label: t("rooms.posty.useDefaults"), disabled, onSelect: () => setRoom.mutate({ id: row.id, reset: ["posty"] }) }] : []),
      { id: "manage_modes", label: t("permissions.manageModes"), divider: true, onSelect: () => router.push("/settings?section=permissions") },
    ] },
    {
      id: "panel",
      label: t("chat.dock"),
      divider: true,
      onSelect: () =>
        openRoom.mutate(row.id, {
          onSuccess: (found) => {
            // Shown in one place at a time: from the page it moves to the panel.
            if (row.id === room) onChoose(0);
            assistant.openSession(found.session);
          },
        }),
    },
    ];
  };
}

const shown = (room: RoomRow, show: Show, words: string) =>
  (show === "all" || (show === "unread" ? room.unread > 0 : (((room.mentions_me ?? 0) + (room.mentions_posty ?? 0)) > 0 || (room.marks ?? []).includes("mentions_me") || (room.marks ?? []).includes("mentions_posty")))) &&
  (!words || `${room.name} ${room.last_text ?? ""}`.toLowerCase().includes(words));

/** Messenger rooms beside the open room's chat, which is the same chat as anywhere: its people's
 *  messages with Posty in it, and every control a chat has (2026-12-08). */
export function MessagesScreen() {
  const agent = useLeadName();
  const params = useSearchParams();
  const router = useRouter();
  const path = usePathname();
  const room = Number(params.get("room")) || 0;
  // A to-do opens its room at the message that asked, or at what Posty prepared (NY-13).
  const message = Number(params.get("message")) || 0;
  const turn = Number(params.get("turn")) || 0;
  const at = message ? { message } : turn ? { turn } : undefined;
  const [box, fit] = useFit();
  const mentionFilter = useSearchParams().get("mentions");
  const [show, setShow] = useState<Show>(mentionFilter === "1" ? "mentions" : "all");
  useEffect(() => { if (mentionFilter === "1") setShow("mentions"); }, [mentionFilter]);
  const [words, setWords] = useState("");
  const rooms = useRooms(ALL_ROOMS);
  const openRoom = useOpenRoomSession();
  const { mutate } = openRoom;
  const selected = useRef(room);
  selected.current = room;
  const [session, setSession] = useState<{ room: number; id: string } | null>(null);
  useEffect(() => {
    if (room > 0 && session?.room !== room) mutate(room, { onSuccess: (found) => { if (selected.current === room) setSession({ room, id: found.session }); } });
  }, [room, session?.room, mutate]);
  // One chat is never live twice: a room opened on the page leaves the panel.
  const { session: panel, leave } = useAssistant();
  const here = session?.room === room ? session.id : null;
  const showing = useRef<string | null>(null);
  useEffect(() => {
    if (here && here !== showing.current && here === panel) leave(here);
    showing.current = here;
  }, [here, panel, leave]);
  const choose = (id: number) => router.replace(id ? `${path}?room=${id}` : path);
  const menu = useRoomMenu(room, choose);

  const rows = rooms.data?.rooms ?? [];
  const chat = !room ? (
    <div className="flex h-full items-center justify-center p-6"><EmptyState icon="chat" title={t("messages.pick")} description={t("messages.pickHelp", { agent })} /></div>
  ) : openRoom.isError ? (
    <div className="p-6"><ErrorState title={t("rooms.error")} onRetry={() => mutate(room, { onSuccess: (found) => { if (selected.current === room) setSession({ room, id: found.session }); } })} /></div>
  ) : session?.room === room ? (
    <RoomConversation key={`${session.id}-${message}-${turn}`} room={room} session={session.id} at={at} />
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
    <RoomList rows={rows} show={show} words={words} room={room} onChoose={choose} menu={menu} />
  );

  return (
    <div className="flex h-full min-h-0 flex-col">
      <PageHeader
        title={t("nav.messages")}
        views={<Segmented label={t("messages.show")} hideLabel value={show} onChange={setShow} options={(["all", "unread", "mentions"] as const).map((value) => ({ value, label: t(`messages.show.${value}`) }))} />}
        action={<HeaderSearch label={t("messages.search")} value={words} onChange={setWords} />}
      />
    <div ref={box} data-testid="messages" data-fit={fit} className="flex min-h-0 flex-1">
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
    </div>
  );
}

function RoomList({ rows, show, words, room, onChoose, menu }: { rows: readonly RoomRow[]; show: Show; words: string; room: number; onChoose: (id: number) => void; menu: MenuFor }) {
  const agent = useLeadName();
  const when = useShortDate();
  const sessions = useRoomSessions();
  const running = new Map((sessions.data?.items ?? []).filter((item) => item.running).map((item) => [item.room, item.status]));
  const found = rows.filter((row) => shown(row, show, words.trim().toLowerCase()));
  // A one-pane phone layout can be narrower than the desktop room list.
  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col">
      <ul aria-label={t("messages.roomList")} className="flex min-h-0 flex-1 flex-col gap-px overflow-y-auto p-2">
        {!found.length ? <li className="p-4"><EmptyState icon="search" title={t("messages.noResults")} description={t("messages.noResultsHelp")} /></li> : null}
        {found.map((row) => (
          <li key={row.id}>
            <ContextMenu items={menu(row)}>
            <Pressable draggable onDragStart={(event) => dragThings(event, [roomThing(row)])} data-testid="messages-room" aria-current={row.id === room || undefined} onClick={() => onChoose(row.id)} className={`focus-ring flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors duration-fast ${row.id === room ? "bg-selected" : "hover:bg-hover"}`}>
              <span className="relative shrink-0"><Avatar name={row.name} icon={roomIcon(row.kind)} size="md" />{running.has(row.id) ? <span className="absolute bottom-0 right-0"><LiveDot tone={running.get(row.id) === "waiting" ? "waiting" : "running"} label={t(running.get(row.id) === "waiting" ? "rooms.waiting" : "rooms.busy", { agent })} /></span> : null}</span>
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="flex items-baseline gap-2">
                  {row.pinned ? <Icon name="roomPin" className="h-3 w-3 shrink-0 self-center text-ink-faint" /> : null}
                  <span className={`min-w-0 flex-1 truncate text-md ${row.unread ? "font-medium text-ink-primary" : "text-ink-primary"}`}>{row.name}</span>
                  {row.last_at ? <span className="shrink-0 text-sm tabular-nums text-ink-faint">{when(row.last_at)}</span> : null}
                </span>
                <span className="flex items-center gap-2">
                  <span className={`min-w-0 flex-1 truncate text-sm ${row.unread ? "text-ink-secondary" : "text-ink-muted"}`}>{running.has(row.id) ? t(running.get(row.id) === "waiting" ? "rooms.waiting" : "rooms.busy", { agent }) : row.last_text ?? row.source_name}</span>
                  {(row.mentions_me ?? 0) > 0 || (row.marks ?? []).includes("mentions_me") ? <span aria-label={t("rooms.tag.mentions_me")} className="shrink-0 rounded-full bg-chat-mention px-1 text-xs font-medium text-chat-mentionInk">{t("rooms.mention.you")}</span> : null}
                  {(row.mentions_posty ?? 0) > 0 || (row.marks ?? []).includes("mentions_posty") ? <span aria-label={t("rooms.tag.mentions_posty", { agent })} className="shrink-0 rounded-full bg-surface-sunken px-1 text-xs text-ink-secondary">{t("rooms.mention.posty", { agent })}</span> : null}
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
            <Pressable draggable onDragStart={(event) => dragThings(event, [roomThing(row)])} data-testid="messages-room" aria-label={row.name} aria-current={row.id === room || undefined} onClick={() => onChoose(row.id)} className={`focus-ring relative flex rounded-full p-1 ${row.id === room ? "bg-selected" : "hover:bg-hover"}`}>
              <Avatar name={row.name} icon={roomIcon(row.kind)} size="md" />
              {row.unread ? <span aria-hidden className="absolute right-0 top-0 h-2 w-2 rounded-full bg-seal-wax" /> : null}
            </Pressable>
          </Tooltip>
          </ContextMenu>
        </li>
      ))}
    </ul>
  );
}
