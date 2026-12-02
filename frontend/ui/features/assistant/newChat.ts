"use client";

import { useRouter } from "next/navigation";
import { useAssistant, useAssistantIfAny } from "./AssistantProvider";

export const NEW_FULL_CHAT = "/agent/sessions/new?view=full";

export const fullChatPath = (id: string) => `/agent/sessions/${encodeURIComponent(id)}?view=full`;

/** Starts a new chat where the person is: in the panel, or full screen staying full screen.
 *  The header's New chat, the switcher's and /new all use it, so they can't differ (2026-12-02:
 *  /new did nothing on the full page, which shows the chat named in its address). */
export function useNewChat(full: boolean): () => void {
  useAssistant(); // The panel's chat must be there.
  return useNewChatIfAny(full) ?? (() => undefined);
}

/** The same where there may be no chat panel, as in quick ask: null there. */
export function useNewChatIfAny(full: boolean): (() => void) | null {
  const assistant = useAssistantIfAny();
  const router = useRouter();
  if (!assistant) return null;
  return () => {
    if (!full) {
      assistant.newChat();
      return;
    }
    assistant.newChat(false);
    router.push(NEW_FULL_CHAT);
  };
}
