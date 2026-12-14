"use client";

import { useState, type ReactNode } from "react";
import type { RoomRow, SessionRow } from "@/ui/client/contracts.generated";
import { useRoomSessions, useRooms } from "@/ui/client/messages";
import { useRouter } from "next/navigation";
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
import { ListGroup, ListRow, MetaDot } from "@/ui/primitives/List";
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

/** Every row leads with a marker, so the list reads as a list under its heading (2026-12-14): a
 *  live dot while it works or waits on the person, ink when it has an answer not yet read, and a
 *  quiet dot for the rest. */
function Lead({ row, fresh }: { row: SessionRow; fresh: boolean }) {
  if (row.status === "waiting") return <LiveDot tone="waiting" />;
  if (row.status === "running" || row.status === "queued") return <LiveDot />;
  if (fresh) return <span aria-hidden className="h-2 w-2 rounded-full bg-ink-primary" />;
  return <MetaDot />;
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
  const fresh = (useUnreadAnswers().data?.items ?? []).some((item) => item.session === row.id);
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
        lead={<Lead row={row} fresh={fresh} />}
        title={row.title}
        onOpen={() => assistant.openSession(row.id)}
        trailing={
          <>
            {subagents}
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

/** The agents' own chats, on the Agents page's tab (2026-12-14): the person rarely needs them, so
 *  they left the person's own Sessions. */
export function AgentChatsList() {
  const sessions = useSessions("");
  const groups = groupSessions(sessions.data?.sessions ?? []);
  if (sessions.isPending) return <Skeleton className="h-6 w-full" />;
  if (sessions.isError) return <ErrorState title={t("sessions.error")} onRetry={() => void sessions.refetch()} />;
  if (!groups.agents.length) return <EmptyState icon="sessions" title={t("sessions.agentChats.empty")} />;
  return <ul data-testid="agent-chats" className="flex flex-col">{groups.agents.map((row) => <Session key={row.id} row={row} groups={groups} />)}</ul>;
}

export function SessionsScreen() {
  const assistant = useAssistant();
  const [search, setSearch] = useState("");
  const sessions = useSessions(search);
  const rows = sessions.data?.sessions ?? [];
  const groups = groupSessions(rows);
  // The agents' chats live on the Agents page; messenger rooms on Messages (2026-12-14).
  const sections: { key: Exclude<keyof typeof groups, "agents" | "children">; title: StringKey; tone?: "waiting" }[] = [
    { key: "waiting", title: "sessions.waitingOnYou", tone: "waiting" },
    { key: "today", title: "switcher.today" },
    { key: "earlier", title: "switcher.earlier" },
  ];
  const shown = sections.filter((section) => groups[section.key].length);
  return (
    <Page label={t("nav.sessions")}>
      {/* The one header row: search and a new chat at its end; then the waiting ones, today's and
          the rest, each group with its count (2026-12-14). */}
      <PageHeader
        title={t("nav.sessions")}
        action={
          <>
            <SearchField label={t("sessions.search")} value={search} onChange={setSearch} />
            <IconButton icon="newChat" label={t("sessions.new")} onClick={() => assistant.newChat()} />
          </>
        }
      />
      {sessions.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {sessions.isError ? <ErrorState title={t("sessions.error")} onRetry={() => void sessions.refetch()} /> : null}
      {sessions.isSuccess && shown.length === 0 ? <EmptyState icon="sessions" title={t("sessions.empty.title")} description={t("sessions.empty.description")} /> : null}
      {shown.map((section) => (
        <ListGroup key={section.key} title={t(section.title)} detail={String(groups[section.key].length)} {...(section.tone ? { tone: section.tone } : {})}>
          {groups[section.key].map((row) => <Session key={row.id} row={row} groups={groups} />)}
        </ListGroup>
      ))}
    </Page>
  );
}
