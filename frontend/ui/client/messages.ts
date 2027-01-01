"use client";

import { t } from "@/ui/strings";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ReplyWhere, RoomPostyRules } from "./contracts.generated";
import { command, query } from "./api";
import { useHomeReady } from "./home";

/** As many rooms as the server lists at once: the Messages page and its unread count. */
export const ALL_ROOMS = 200;

/** Rooms from the person's messengers (SUBAGENTS_RESEARCH_MESSAGES_PLAN Part C): pinned, then the
 *  most active. Kept fresh by messages events, never polled. */
export function useRooms(active = 10) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["message-rooms", active], queryFn: () => query("messages.rooms", { active }), enabled: ready });
}

/** Each room's chat, and whether an agent is working in it: the rooms' rows pulse while it does. */
export function useRoomSessions() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["room-sessions"], queryFn: () => query("messages.roomSessions", {}), enabled: ready });
}

/** `reach`: also as far back as this message, to open the room at it. */
export function useRoom(id: number, before: number | null = null, reach: number | null = null) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["message-room", id, before, reach], queryFn: () => query("messages.room", { id, before, limit: 200, reach }), enabled: ready && id > 0 });
}

function useRoomCommand<T>(run: (input: T) => Promise<unknown>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => Promise.all([
      client.invalidateQueries({ queryKey: ["message-rooms"] }),
      client.invalidateQueries({ queryKey: ["message-room"] }),
      client.invalidateQueries({ queryKey: ["messenger"] }),
    ]),
  });
}

export const useMarkRoomRead = () => useRoomCommand((id: number) => command("messages.read", { id }));
/** Off, Ask, Auto: the one set of words for what Posty does in a chat. */
export const replyOptions = () => (["off", "ask", "auto"] as const).map((value) => ({ value, label: t(`rooms.reply.${value}`) }));

export const useSetRoom = () => useRoomCommand((input: { id: number; pinned?: boolean; posty?: RoomPostyRules; reply_where?: ReplyWhere; reset?: ("posty" | "reply_where")[] }) => command("messages.room.set", input));
export const useSendToRoom = () => useRoomCommand((input: { room: number; text: string; reply_to: number }) => command("messages.send", input));
export const useForwardMessage = () => useRoomCommand((input: { message: number; room: number; line: string }) => command("messages.forward", input));
export const useEditMessage = () => useRoomCommand((input: { message: number; text: string }) => command("messages.edit", input));
export const useDeleteMessage = () => useRoomCommand((message: number) => command("messages.delete", { message }));
export function useAskBeforeSending() {
  const client = useQueryClient();
  return useMutation({ mutationFn: (id: number) => command("messages.askAgain", { id }), onSuccess: () => client.invalidateQueries({ queryKey: ["room-sessions"] }) });
}
export const useOpenRoomSession = () => useMutation({ mutationFn: (id: number) => command("messages.roomSession", { id }) });


export function useMessageSummary() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["message-rooms", "summary"], queryFn: () => query("messages.summary", {}), enabled: ready });
}

/** Settings › Messenger: its connection, sending switches, room defaults and failed sends. */
export function useMessenger() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["messenger"], queryFn: () => query("messages.messenger", {}), enabled: ready });
}

export const useSetMessenger = () => useRoomCommand((input: { source: string; send?: boolean; posty_tag?: boolean; defaults?: RoomPostyRules }) => command("messages.messenger.set", input));
export const useRetrySend = () => useRoomCommand((id: string) => command("messages.outbox.retry", { id }));
