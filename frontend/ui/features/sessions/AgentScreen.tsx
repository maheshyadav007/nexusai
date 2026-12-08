"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { isManagedSession, useSession } from "@/ui/client/sessions";
import { ConversationSwitcher } from "@/ui/features/assistant/ConversationSwitcher";
import { ChatViewActions } from "@/ui/features/assistant/ChatViewActions";
import { RoomHeader } from "@/ui/features/assistant/RoomMessages";
import { SessionChat } from "@/ui/features/assistant/SessionChat";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { t } from "@/ui/strings";
import { SESSION_STATES } from "./SessionsScreen";

export function PanelEntry({ id }: { id: string | null }) {
  const assistant = useAssistant();
  const opened = useRef(false);
  useEffect(() => {
    if (opened.current || !assistant.ready) return;
    opened.current = true;
    if (id) assistant.openSession(id);
    else assistant.openDraft();
  }, [assistant, id]);
  return null;
}

export function AgentScreen({ id }: { id: string }) {
  const full = useSearchParams().get("view") === "full";
  return full ? <FullAgentScreen id={id} /> : <PanelEntry id={id} />;
}

export function FullAgentScreen({ id, onLeave }: { id: string; onLeave?: () => void }) {
  const session = useSession(id);
  const row = session.data?.session;
  const state = row ? SESSION_STATES[row.status] : undefined;
  const waiting = row?.status === "waiting";
  if (row?.room) {
    return (
      <div className="flex h-full min-h-0 flex-col">
        <RoomHeader room={row.room} session={id} onLeave={onLeave} />
        <div className="mx-auto flex min-h-0 w-full max-w-reading flex-1 flex-col"><SessionChat key={id} id={id} full /></div>
      </div>
    );
  }
  return (
    <div className="mx-auto flex h-full max-w-reading flex-col">
      <header className="flex flex-col gap-1 p-4 pb-2">
        <div className="flex items-center justify-between gap-3">
        {/* The same switcher as the panel's, so any chat or a new one is one click away (2026-12-02). */}
        <div className="flex min-w-0 items-center gap-1">
          <h1 className="sr-only">{row?.title ?? t("chat.new")}</h1>
          <ConversationSwitcher full session={id} />
          {state ? (
            <p role="status" data-testid="session-status" className={`ml-2 flex shrink-0 items-center gap-1 text-sm ${waiting ? "font-medium text-accent-default" : "text-ink-muted"}`}>
              <StatusDot tone={state.tone} />
              {t(state.label)}
            </p>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <ChatViewActions session={id} full onLeave={onLeave} />
        </div>
        </div>
        {row?.untrusted ? <p className="text-sm text-ink-muted">{t("sessions.untrusted")}</p> : null}
      </header>
      <SessionChat key={id} id={id} full />
    </div>
  );
}
