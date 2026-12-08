"use client";

import { useRouter } from "next/navigation";
import { IconButton } from "@/ui/primitives/IconButton";
import { t } from "@/ui/strings";
import { useAssistant } from "./AssistantProvider";
import { NEW_FULL_CHAT, fullChatPath, useNewChat } from "./newChat";

/** The same view controls on the dock and full page; never starts another agent run. onLeave: a
 *  page that shows the chat itself, as Messages does, lets go of it once it moves to the panel. */
export function ChatViewActions({ session, full = false, onLeave }: { session: string | null; full?: boolean; onLeave?: () => void }) {
  const assistant = useAssistant();
  const router = useRouter();
  const startNew = useNewChat(full);
  const leave = (showPanel: boolean) => {
    if (session) assistant.openSession(session);
    else assistant.openDraft();
    assistant.setOpen(showPanel);
    onLeave?.();
  };
  return <div className="flex shrink-0 items-center gap-1">
    <IconButton icon="newChat" label={t("chat.new")} disabled={assistant.starting} onClick={startNew} />
    {full ? <IconButton icon="pin" label={t("chat.dock")} onClick={() => leave(true)} /> : <IconButton icon="openFull" label={t("chat.expand")} disabled={assistant.starting} onClick={() => { assistant.setOpen(false); router.push(session ? fullChatPath(session) : NEW_FULL_CHAT); }} />}
    <IconButton icon="minimize" label={t("chat.minimize")} onClick={() => full ? leave(false) : assistant.setOpen(false)} />
  </div>;
}
