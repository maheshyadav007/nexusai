"use client";

import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { command, query } from "./api";
import type { SessionRow, CreateSession, DecideApproval, DecideApprovals, Permissions, SaveWakeUp, AttachToSession, ToolApproval } from "./contracts.generated";
import { useState, useSyncExternalStore } from "react";
import { useHomeReady } from "./home";

export function useSessions(search: string) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["sessions", search], queryFn: () => query("sessions.list", { query: search }), enabled: ready });
}

export function useSession(id: string) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["session", id], queryFn: () => query("session.get", { id }), enabled: ready && id !== "" });
}

function useSessionCommand<T, R>(run: (input: T) => Promise<R>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["sessions"] });
      void client.invalidateQueries({ queryKey: ["session"] });
    },
  });
}

// Kept in memory, because a link would put what the person typed in their browser history.
const firstMessages = new Map<string, string>();

/** The session screen sends this when it opens. */
export const leaveFirstMessage = (id: string, text: string) => void firstMessages.set(id, text);

export function takeFirstMessage(id: string): string | undefined {
  const text = firstMessages.get(id);
  firstMessages.delete(id);
  return text;
}

export const useCreateSession = () => useSessionCommand((input: CreateSession) => command("session.create", input));
export const useAnswerSession = () => useSessionCommand((input: { id: string; answer: string }) => command("session.answer", input));
export const useStopSession = () => useSessionCommand((id: string) => command("session.stop", { id }));
// Messages typed while the chat's agent works. They wait in the chat and go together when it's free.
export const useSessionQueue = (session: string) => useQuery({ queryKey: ["session-queue", session], queryFn: () => query("session.queue", { session }) });
export const useQueueMessage = () => useSessionCommand((input: { session: string; text: string }) => command("session.queue.add", input));
export const useEditQueued = () => useSessionCommand((input: { id: number; text: string }) => command("session.queue.edit", input));
export const useRemoveQueued = () => useSessionCommand((id: number) => command("session.queue.remove", { id }));
/** Adds to what's in a chat's box, whichever screen it comes from. */
export function useAttach() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, refs }: { id: string; refs: readonly string[] }) => command("session.attach", { id, refs: refs as AttachToSession["refs"] }),
    onSuccess: (context, { id }) => client.setQueryData(["session-context", id], context),
  });
}
/** Web pages put in the box, opened once each: whether they can be read is known before sending. */
export function useLinkPages(urls: readonly string[]) {
  return useQueries({ queries: urls.map((url) => ({ queryKey: ["link", url], queryFn: () => command("chat.readLink", { url }), staleTime: Infinity, retry: false })) });
}
// A chat's wake-ups. Whatever changes them says so (wakeups.changed), so nothing asks again here.
export const useWakeUps = (session: string) => useQuery({ queryKey: ["wakeups", session], queryFn: () => query("wakeups.list", { session }) });
/** Every chat's that wait, run or need the person, for the Routines page. */
export const useAllWakeUps = () => useQuery({ queryKey: ["wakeups", "all"], queryFn: () => query("wakeups.list", {}) });
export const useFinishedWakeUps = (wanted: boolean) => useQuery({ queryKey: ["wakeups", "finished"], queryFn: () => query("wakeups.list", { finished: true }), enabled: wanted });
export const useWakeUp = (id: number) => useQuery({ queryKey: ["wakeups", "one", id], queryFn: () => query("wakeups.get", { id }), retry: false });
export const useSaveWakeUp = () => useMutation({ mutationFn: (input: SaveWakeUp) => command("wakeups.save", input) });
export const useWakeUpAction = () => useMutation({ mutationFn: ({ action, id }: { action: "cancel" | "undo" | "runNow" | "seen"; id: number }) => command(`wakeups.${action}`, { id }) });
// Chats with an answer the person hasn't seen; the backend decides, so every screen agrees.
export const useUnreadAnswers = () => useQuery({ queryKey: ["unread-answers"], queryFn: () => query("sessions.unread", {}) });
// What / and @ offer, from the one registry, and what @ points at as the person types.
export const useChatEntries = () => useQuery({ queryKey: ["chat-entries"], queryFn: () => query("chat.entries", {}), staleTime: 60_000 });
export function useChatThings(text: string) {
  const wanted = text.trim();
  return useQuery({ queryKey: ["chat-things", wanted], queryFn: () => query("chat.things", { text: wanted }), enabled: wanted.length >= 2, staleTime: 30_000 });
}
export const useMarkSeen = () => useSessionCommand((id: string) => command("session.seen", { id }));
export const useSendQueueNow = () => useSessionCommand((id: string) => command("session.queue.sendNow", { id }));
export const useRenameSession = () => useSessionCommand((input: { id: string; title: string }) => command("session.rename", input));
export const usePinSession = () => useSessionCommand((input: { id: string; pinned: boolean }) => command("session.pin", input));
/** Gone for good: whoever shows the chat leaves it first, so it isn't asked for again. */
export function useDeleteSession(leave: (id: string) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => command("session.delete", { id }),
    onSuccess: (_done, id) => {
      clearChatDraft(id);
      leave(id);
      void client.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
}
/** The model and thinking level last picked in any chat: a new chat starts on them. */
export const useChatChoice = () =>
  useQuery({ queryKey: ["sessions", "choice"], queryFn: async () => { const found = await query("chat.choice", {}); return { model: found.model ?? null, effort: found.effort ?? null }; } });
export function useSaveChatChoice() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { model: string | null; effort: string | null }) => command("chat.choice.save", input),
    onMutate: (input) => client.setQueryData(["sessions", "choice"], input),
  });
}
export const useSetSessionModel = () => useSessionCommand((input: { id: string; model: string | null; effort: string | null }) => command("session.setModel", input));
export const useChooseVersion = () => useSessionCommand((input: { id: string; turn: number }) => command("session.chooseVersion", input));
export const useRateMessage = () => useMutation({ mutationFn: (input: { turn: number; value: "up" | "down" | null }) => command("message.rate", input) });

export function useApprovals() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["approvals"], queryFn: () => query("approvals.list", {}), enabled: ready });
}

export function useDecideApproval() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: DecideApproval) => command("approvals.decide", input),
    onSuccess: () => client.invalidateQueries({ queryKey: ["approvals"] }),
  });
}

export function useDecideApprovals() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: DecideApprovals) => command("approvals.decideMany", input),
    onSuccess: () => client.invalidateQueries({ queryKey: ["approvals"] }),
  });
}

/** One session's requests to use one tool. A run can make many at once, and they're one decision. */
export function groupApprovals(approvals: readonly ToolApproval[]): ToolApproval[][] {
  const groups = new Map<string, ToolApproval[]>();
  for (const approval of approvals) {
    const key = `${approval.session}:${approval.tool}`;
    groups.set(key, [...(groups.get(key) ?? []), approval]);
  }
  return [...groups.values()];
}

export function useModelCall(session: string, enabled: boolean) {
  return useQuery({ queryKey: ["model-call", session], queryFn: () => query("modelCall.get", { session }), enabled, staleTime: 0 });
}

export function usePermissions() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["permissions"], queryFn: () => query("permissions.get", {}), enabled: ready });
}

export function usePermissionModes() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["permissions", "modes"], queryFn: () => query("permissions.modes", {}), enabled: ready });
}

export function useSavePermissions() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (permissions: Permissions) => command("permissions.save", permissions),
    onSuccess: (permissions) => {
      client.setQueryData(["permissions"], permissions);
      void client.invalidateQueries({ queryKey: ["permissions"] });
    },
  });
}

/** Managed chats are driven by agents; free-form conversation belongs in a personal chat. */
export const isManagedSession = (row: Pick<SessionRow, "agent"> | undefined) => Boolean(row && row.agent !== "session");

// Unsent drafts survive view changes, without writing their contents to browser storage.
const drafts = new Map<string, unknown>();
const draftReaders = new Set<() => void>();
const onDrafts = (reader: () => void) => {
  draftReaders.add(reader);
  return () => void draftReaders.delete(reader);
};
const draftsChanged = () => draftReaders.forEach((reader) => reader());
export const setChatDraft = (id: string, value: unknown) => {
  drafts.set(id, value);
  draftsChanged();
};
export const clearChatDraft = (id: string) => {
  drafts.delete(id);
  draftsChanged();
};
export const getChatDraft = (id: string): unknown => drafts.get(id);
export function useChatDraft<T>(id: string, initial: T): [T, (value: T | ((current: T) => T)) => void] {
  const [first] = useState(initial);
  // Read from where it's kept, so what's put in it from elsewhere shows at once.
  const saved = () => drafts.get(id) as T | undefined;
  const value = useSyncExternalStore(onDrafts, saved, saved) ?? first;
  // An update function builds on the latest draft, so two changes in one go both stay.
  return [value, (next) => setChatDraft(id, typeof next === "function" ? (next as (current: T) => T)(saved() ?? first) : next)];
}
