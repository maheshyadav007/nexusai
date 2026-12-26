"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { isManagedSession, useSession } from "@/ui/client/sessions";
import { useChatTask } from "@/ui/features/assistant/Work";
import { SessionHeader } from "@/ui/features/assistant/SessionHeader";
import { useOwnTask } from "@/ui/features/planner/TaskCards";
import { ChatViewActions } from "@/ui/features/assistant/ChatViewActions";
import { SessionChat } from "@/ui/features/assistant/SessionChat";
import { StateMark } from "@/ui/primitives/StateMark";
import { t } from "@/ui/strings";
import { SESSION_STATES, sessionMark } from "./SessionsScreen";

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
  const work = useChatTask(id)?.task;
  const task = useOwnTask(id);
  // Work says itself where it is, in its header.
  const state = row && !work && !task ? SESSION_STATES[row.status] : undefined;
  const mark = row ? sessionMark(row.status) : null;
  const waiting = row?.status === "waiting";
  return (
    <div className="mx-auto flex h-full max-w-reading flex-col">
      <header className="flex flex-col gap-1 p-4 pb-2">
        <div className="flex items-center justify-between gap-3">
        {/* The same switcher as the panel's, so any chat or a new one is one click away (2026-12-02). */}
        <div className="flex min-w-0 items-center gap-1">
          <h1 className="sr-only">{row?.title ?? t("chat.new")}</h1>
          <SessionHeader session={id} full />
          {state ? (
            <p role="status" data-testid="session-status" className={`ml-2 flex shrink-0 items-center gap-1 text-sm ${waiting ? "font-medium text-accent-default" : "text-ink-muted"}`}>
              {mark ? <StateMark state={mark} /> : null}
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
