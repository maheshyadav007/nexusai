"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { AiLevel } from "./contracts.generated";
import { command, query } from "./api";
import { useHomeReady } from "./home";

/** Rooms from the person's messengers (SUBAGENTS_RESEARCH_MESSAGES_PLAN Part C): pinned, then the
 *  most active. Kept fresh by messages events, never polled. */
export function useRooms() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["message-rooms"], queryFn: () => query("messages.rooms", { active: 10 }), enabled: ready });
}

/** Each room's chat, and whether an agent is working in it: the rooms' rows pulse while it does. */
export function useRoomSessions() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["room-sessions"], queryFn: () => query("messages.roomSessions", {}), enabled: ready });
}

export function useRoom(id: number, before: number | null = null) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["message-room", id, before], queryFn: () => query("messages.room", { id, before, limit: 200 }), enabled: ready && id > 0 });
}

function useRoomCommand<T>(run: (input: T) => Promise<unknown>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["message-rooms"] });
      void client.invalidateQueries({ queryKey: ["message-room"] });
    },
  });
}

export const useMarkRoomRead = () => useRoomCommand((id: number) => command("messages.read", { id }));
export const useSetRoom = () => useRoomCommand((input: { id: number; pinned?: boolean; ai_level?: AiLevel }) => command("messages.room.set", input));
export const useOpenRoomSession = () => useMutation({ mutationFn: (id: number) => command("messages.roomSession", { id }) });
