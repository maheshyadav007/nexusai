"use client";

import { useState, type ReactNode } from "react";
import type { RoomRow, SessionRow } from "@/ui/client/contracts.generated";
import { useOpenRoomSession, useRoomSessions, useRooms } from "@/ui/client/messages";
import { Badge } from "@/ui/primitives/Badge";
import { useShortDate, useTimeOnly } from "@/ui/client/format";
import { isManagedSession, useArchiveSession, useSessions, useUnreadAnswers } from "@/ui/client/sessions";
import { useLeadName } from "@/ui/client/home";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { Icon } from "@/ui/icons";
import { IconButton } from "@/ui/primitives/IconButton";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { ListGroup, ListRow } from "@/ui/primitives/List";
import { LiveDot } from "@/ui/primitives/LiveDot";
import { Page, SearchField } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Pressable } from "@/ui/primitives/Pressable";
import { Turn } from "@/ui/primitives/Motion";
import { useRememberedFold } from "@/ui/shell/SidebarFold";
import { t, type StringKey } from "@/ui/strings";
import { allChildren, groupSessions, type SessionGroups } from "./sessionGroups";

export const SESSION_STATES: Readonly<Record<string, { label: StringKey; tone: "running" | "waiting" | "done" | "failed" | "idle" }>> = {
  queued: { label: "sessions.status.queued", tone: "waiting" },
  running: { label: "sessions.status.running", tone: "running" },
  waiting: { label: "sessions.status.waiting", tone: "waiting" },
  done: { label: "sessions.status.done", tone: "done" },
  failed: { label: "sessions.status.failed", tone: "failed" },
  stopped: { label: "sessions.status.stopped", tone: "idle" },
};

/** Only a chat that's doing something, or waiting on the person, gets a mark; the rest lead with
 *  nothing, since an icon on every row says nothing (2026-12 look). */
function Lead({ row }: { row: SessionRow }) {
  if (row.status === "waiting") return <LiveDot tone="waiting" />;
  if (row.status === "running" || row.status === "queued") return <LiveDot />;
  return null;
}

function When({ row }: { row: SessionRow }) {
  const time = useTimeOnly();
  const day = useShortDate();
  const today = new Date(row.updated).toDateString() === new Date().toDateString();
  return <span className="w-guide text-right text-sm tabular-nums text-ink-muted">{today ? time(row.updated) : day(row.updated)}</span>;
}

function Session({ row, groups }: { row: SessionRow; groups?: SessionGroups }) {
  const assistant = useAssistant();
  const archive = useArchiveSession();
  const state = SESSION_STATES[row.status];
  const under = groups?.children[row.id] ?? [];
  const working = groups ? allChildren(groups, row.id).filter((child) => child.status === "running" || child.status === "queued").length : 0;
  const fold = useRememberedFold(`session-children-${row.id}`, false, false);
  // One line: what the person asked, and when. Subagents fold open from the row itself (2026-12-06).
  const subagents = under.length && groups ? (
    <Pressable aria-expanded={fold.open} aria-label={t("sessions.subagents.label", { title: row.title })} onClick={fold.toggle} className="focus-ring flex items-center gap-1 rounded-md px-2 py-1 text-sm text-ink-muted transition-colors duration-fast hover:text-ink-primary">
      <span>{under.length === 1 ? t("sessions.subagents.one") : t("sessions.subagents", { count: under.length })}</span>
      {working ? <LiveDot /> : null}
      <Turn open={fold.open}><Icon name="chevronRight" className="h-3 w-3" /></Turn>
    </Pressable>
  ) : null;
  const line = (
    <ContextMenu items={[{ id: "open", label: t("menu.open"), onSelect: () => assistant.openSession(row.id) }, ...(!isManagedSession(row) ? [{ id: "archive", label: t("menu.archive"), icon: "archive" as const, onSelect: () => archive.mutate(row.id) }] : [])]}>
      <ListRow
        testid="session-row"
        state={row.status}
        plain
        title={row.title}
        onOpen={() => assistant.openSession(row.id)}
        trailing={
          <>
            {subagents}
            <Lead row={row} />
            {row.status === "waiting" ? <span className="text-sm font-medium text-agent-waiting">{t("switcher.yourAnswer")}</span> : null}
            {row.status === "failed" && state ? <span className="text-sm text-status-danger">{t(state.label)}</span> : null}
            <When row={row} />
          </>
        }
      />
    </ContextMenu>
  );
  if (!under.length || !groups) return line;
  // Its subagents (and a long task's own chat) open under it, indented.
  return (
    <>
      {line}
      {fold.open ? <li className="pl-6" data-testid="session-children"><ul className="flex flex-col">{under.map((child) => <Session key={child.id} row={child} groups={groups} />)}</ul></li> : null}
    </>
  );
}

/** The heading of a group that folds: its name and count, and a chevron. No line, no box. */
function FoldHead({ title, count, extra, open, onToggle }: { title: string; count: number; extra?: ReactNode; open: boolean; onToggle: () => void }) {
  return (
    <Pressable aria-expanded={open} onClick={onToggle} className="focus-ring flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-md text-ink-primary transition-colors duration-fast hover:bg-surface-raised">
      <span>{title}</span>
      <span className="text-sm tabular-nums text-ink-muted">{count}</span>
      {extra}
      <span className="ml-auto text-ink-muted"><Turn open={open}><Icon name="chevronRight" className="h-3 w-3" /></Turn></span>
    </Pressable>
  );
}

/** Rooms from the person's messengers, as one folded group at the top (Part C): pinned rooms and
 *  the most active, each with its source, unread count and a marker when it names them or an agent. */
function Rooms() {
  const rooms = useRooms();
  const chats = useRoomSessions().data?.items ?? [];
  const lead = useLeadName();
  const answered = new Set((useUnreadAnswers().data?.items ?? []).map((item) => item.session));
  const assistant = useAssistant();
  const openRoom = useOpenRoomSession();
  // A room opens in the chat, like any chat: its people's messages, with Posty in it.
  const open = (room: number) => openRoom.mutate(room, { onSuccess: (found) => assistant.openSession(found.session) });
  const rows: readonly RoomRow[] = rooms.data?.rooms ?? [];
  const unread = rows.reduce((sum, room) => sum + room.unread, 0);
  const fold = useRememberedFold("sessions-rooms", false, false);
  if (!rows.length) return null;
  return (
    <section aria-label={t("sessions.rooms")} data-testid="message-rooms" className="flex flex-col">
      <FoldHead title={t("sessions.rooms")} count={rows.length} extra={unread ? <Badge tone="accent">{t("rooms.unread", { count: unread })}</Badge> : null} open={fold.open} onToggle={fold.toggle} />
      {fold.open ? (
        <ul className="flex flex-col pl-3">
          {rows.map((room) => (
            <ListRow
              key={room.id}
              testid="room-row"
              plain
              title={room.name}
              onOpen={() => open(room.id)}
              lead={<Icon name={room.pinned ? "pin" : "chat"} className="h-4 w-4 text-ink-muted" />}
              trailing={
                <>
                  {/* What it was about stays in words until the person writes there again. */}
                  {(room.marks ?? []).map((mark) => <Badge key={mark} tone={mark === "mentions_me" ? "warning" : "neutral"}>{t(`rooms.tag.${mark}` as StringKey)}</Badge>)}
                  {chats.some((chat) => chat.room === room.id && chat.running) ? <LiveDot label={t("rooms.working", { agent: lead })} /> : null}
                  {chats.some((chat) => chat.room === room.id && answered.has(chat.session)) ? <LiveDot tone="waiting" label={t("rooms.newAnswer", { agent: lead })} /> : null}
                  {room.unread ? <Badge tone="accent">{t("rooms.unread", { count: room.unread })}</Badge> : null}
                </>
              }
            />
          ))}
        </ul>
      ) : null}
    </section>
  );
}

/** The agents' own chats, folded into one row at the top: the person rarely needs them, so they
 *  take one line and leave the page to their own chats. It opens by itself when a search finds
 *  something in them, and otherwise stays as the person left it. */
function AgentChats({ rows, found }: { rows: readonly SessionRow[]; found: boolean }) {
  const fold = useRememberedFold("sessions-agent-chats", false, found);
  if (!rows.length) return null;
  return (
    <section aria-label={t("sessions.agentChats")} data-testid="agent-chats" className="flex flex-col">
      <FoldHead title={t("sessions.agentChats")} count={rows.length} open={fold.open} onToggle={fold.toggle} />
      {fold.open ? <ul className="flex flex-col pl-3">{rows.map((row) => <Session key={row.id} row={row} />)}</ul> : null}
    </section>
  );
}

export function SessionsScreen() {
  const assistant = useAssistant();
  const [search, setSearch] = useState("");
  const [searching, setSearching] = useState(false);
  const sessions = useSessions(search);
  const rows = sessions.data?.sessions ?? [];
  const groups = groupSessions(rows);
  // The agents' chats are one folded row above these, not a section of their own.
  const sections: { key: Exclude<keyof typeof groups, "agents" | "children">; title: StringKey; tone?: "waiting" }[] = [
    { key: "waiting", title: "sessions.waitingOnYou", tone: "waiting" },
    { key: "today", title: "switcher.today" },
    { key: "earlier", title: "switcher.earlier" },
  ];
  const shown = sections.filter((section) => groups[section.key].length);
  const agents = groups.agents;
  return (
    <Page label={t("nav.sessions")}>
      {/* A heading, then one short list (2026-12-06): no counts line, no filter; the waiting ones
          are their own group at the top, and search opens from its icon. */}
      <PageHeader
        title={t("nav.sessions")}
        action={
          <span className="flex items-center gap-1">
            <IconButton icon="search" label={t("sessions.search")} aria-expanded={searching || Boolean(search)} onClick={() => setSearching((value) => !value)} />
            <IconButton icon="newChat" label={t("sessions.new")} onClick={() => assistant.newChat()} />
          </span>
        }
      />
      {searching || search ? <SearchField label={t("sessions.search")} value={search} onChange={setSearch} /> : null}
      {sessions.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {sessions.isError ? <ErrorState title={t("sessions.error")} onRetry={() => void sessions.refetch()} /> : null}
      {sessions.isSuccess && (rows.length === 0 || (shown.length === 0 && agents.length === 0)) ? <EmptyState icon="sessions" title={t("sessions.empty.title")} description={t("sessions.empty.description")} /> : null}
      {/* The two folded groups sit together, as one short block above the person's own chats. */}
      <div className="flex flex-col">
        <AgentChats rows={agents} found={Boolean(search.trim())} />
        {!search.trim() ? <Rooms /> : null}
      </div>
      {shown.map((section) => (
        <ListGroup key={section.key} title={t(section.title)} {...(section.tone ? { tone: section.tone } : {})}>
          {groups[section.key].map((row) => <Session key={row.id} row={row} groups={groups} />)}
        </ListGroup>
      ))}
    </Page>
  );
}
