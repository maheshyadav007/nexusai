"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { command, query } from "./api";
import { useHomeReady } from "./home";
import { t } from "@/ui/strings";

export function useNotifications(kind: string | null) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["notifications", kind], queryFn: () => query("notifications.list", { kind }), enabled: ready });
}

export function useClearNotifications() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (kind: string | null) => command("notifications.clear", { kind }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });
}

export function useRestoreNotifications() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (ids: number[]) => command("notifications.restore", { ids }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });
}

export function useMarkRead() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number | null) => command("notifications.markRead", { id }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });
}

/** The conversation a notification opens, when it opens one: a mail link ending in 42 is 42. */
export const threadOfLink = (link: string | null | undefined): number | null => {
  const found = link?.match(/^\/mail\/(?:[^/?#]+\/)*(\d+)(?:[?#]|$)/)?.[1];
  return found ? Number(found) : null;
};

/** NT-6: notifications from a sender stop; muted false lets them through again (Undo). One from
 *  before senders were kept has none: its conversation's newest sender is the one, as it is for
 *  new ones. Resolves to who was muted. */
export function useMuteNotifications() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ about, thread, muted }: { about: string; thread?: number | null; muted: boolean }) => {
      const who = about || (thread ? (await query("thread.get", { id: thread })).messages.at(-1)?.from_addr ?? "" : "");
      if (!who) throw new Error(t("notifications.muteUnknown"));
      await command("notifications.mute", { about: who, muted });
      return who;
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });
}
