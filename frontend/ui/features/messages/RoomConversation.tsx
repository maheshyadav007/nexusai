"use client";

import { useState } from "react";
import { participantHandle } from "@/ui/client/messageIdentity";
import { useRoom } from "@/ui/client/messages";
import { useSession } from "@/ui/client/sessions";
import type { OpenAt } from "@/ui/features/assistant/RoomMessages";
import { SessionChat } from "@/ui/features/assistant/SessionChat";
import { SESSION_STATES } from "@/ui/features/sessions/SessionsScreen";
import { Icon } from "@/ui/icons";
import { roomIcon } from "@/ui/features/messages/roomIcon";
import { PersonCard } from "@/ui/features/messages/PersonCard";
import { Avatar } from "@/ui/primitives/Avatar";
import { Dialog } from "@/ui/primitives/Dialog";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { StatusDot } from "@/ui/primitives/StatusDot";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";

/** The room keeps its identity while Posty works privately alongside its human conversation. */
export function RoomConversation({ room, session, at }: { room: number; session: string; at?: OpenAt | undefined }) {
  const view = useRoom(room);
  const run = useSession(session);
  const [details, setDetails] = useState(false);
  const row = view.data?.room;
  const profileOf = (id: string) => view.data?.people?.find((person) => person.source_person_id === id);
  // A DM's avatar is the other person: it opens their card.
  const other = row?.kind === "direct" ? view.data?.members?.find((member) => member.source_person_id === row.person) : undefined;
  const status = run.data?.session.status;
  const state = status ? SESSION_STATES[status] : undefined;
  const active = status === "running" || status === "queued" || status === "waiting" || status === "failed";
  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex h-header shrink-0 items-center gap-3 border-b border-line-subtle bg-surface-page px-4">
        {row && other ? (
          <PersonCard person={other} profile={profileOf(other.source_person_id)} room={room} trigger={<Pressable aria-label={other.display_name || row.name} className="shrink-0 rounded-full"><Avatar name={row.name} size="sm" /></Pressable>} />
        ) : row ? <Pressable aria-label={t("rooms.details")} onClick={() => setDetails(true)} className="shrink-0 rounded-full"><Avatar name={row.name} icon={roomIcon(row.kind)} size="sm" /></Pressable> : null}
        <div className="min-w-0 flex-1">
          <h1 className="flex min-w-0 items-center gap-2 text-lg font-medium text-ink-primary">
            <span className="truncate">{row?.name ?? t("nav.messages")}</span>
            {row?.read_only ? <span data-testid="room-read-only" className="flex shrink-0 items-center gap-1 text-sm font-normal text-ink-muted"><Icon name="readOnly" className="h-3 w-3" />{t("rooms.readOnly")}</span> : null}
          </h1>
          <p className="truncate text-sm text-ink-muted">{row ? t("rooms.participants.count", { count: view.data?.members?.length ?? 0 }) : t("rooms.loading")}</p>
        </div>
        {active && state ? <p role="status" data-testid="room-activity" className="flex shrink-0 items-center gap-2 text-sm text-ink-secondary"><StatusDot tone={state.tone} />{t(state.label)}</p> : null}
      </header>
      <div className="mx-auto flex min-h-0 w-full max-w-reading flex-1 flex-col">
        {view.isError ? <div className="p-4"><ErrorState title={t("rooms.error")} onRetry={() => void view.refetch()} /></div> : null}
        <SessionChat key={session} id={session} full at={at} />
      </div>
      <Dialog title={t("rooms.details")} description={row?.name} open={details} onOpenChange={setDetails}>
        <div className="flex min-w-0 flex-col gap-4">
          {view.data?.topic ? <p className="break-words text-md text-ink-secondary">{view.data.topic}</p> : null}
          <h2 className="text-md font-medium">{t("rooms.participants.count", { count: view.data?.members?.length ?? 0 })}</h2>
          <ul aria-label={t("rooms.participants")} className="flex max-h-popover min-h-0 flex-col gap-3 overflow-y-auto">
            {(view.data?.members ?? []).map((member) => <li key={member.source_person_id}>
              <PersonCard person={member} profile={profileOf(member.source_person_id)} room={room} trigger={<Pressable className="focus-ring flex w-full min-w-0 items-center gap-3 rounded-md text-left hover:bg-hover">
                <Avatar name={member.display_name || participantHandle(member.source_person_id)} icon={profileOf(member.source_person_id)?.is_bot ? "bot" : undefined} size="sm" />
                <span className="min-w-0"><span className="block text-md text-ink-primary">{member.display_name || participantHandle(member.source_person_id)}</span><span title={member.source_person_id} className="block break-all text-sm text-ink-muted">{participantHandle(member.source_person_id)}</span></span>
              </Pressable>} />
            </li>)}
          </ul>
        </div>
      </Dialog>
    </div>
  );
}
