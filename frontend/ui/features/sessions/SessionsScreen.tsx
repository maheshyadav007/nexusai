"use client";

import { useState } from "react";
import type { SessionRow } from "@/ui/client/contracts.generated";
import { useShortDate, useTimeOnly } from "@/ui/client/format";
import { isManagedSession, useArchiveSession, useSessions } from "@/ui/client/sessions";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { ContextMenu } from "@/ui/primitives/ContextMenu";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { ListGroup, ListRow } from "@/ui/primitives/List";
import { LiveDot } from "@/ui/primitives/LiveDot";
import { Page, PageToolbar, SearchField } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Segmented } from "@/ui/primitives/Segmented";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { Pressable } from "@/ui/primitives/Pressable";
import { Turn } from "@/ui/primitives/Motion";
import { useRememberedFold } from "@/ui/shell/SidebarFold";
import { t, tn, type StringKey } from "@/ui/strings";
import { groupSessions } from "./sessionGroups";

export const SESSION_STATES: Readonly<Record<string, { label: StringKey; tone: "running" | "waiting" | "done" | "failed" | "idle" }>> = {
  queued: { label: "sessions.status.queued", tone: "waiting" },
  running: { label: "sessions.status.running", tone: "running" },
  waiting: { label: "sessions.status.waiting", tone: "waiting" },
  done: { label: "sessions.status.done", tone: "done" },
  failed: { label: "sessions.status.failed", tone: "failed" },
  stopped: { label: "sessions.status.stopped", tone: "idle" },
};

type Filter = "all" | "waiting";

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

function Session({ row }: { row: SessionRow }) {
  const assistant = useAssistant();
  const archive = useArchiveSession();
  const state = SESSION_STATES[row.status];
  return (
    <ContextMenu items={[{ id: "open", label: t("menu.open"), onSelect: () => assistant.openSession(row.id) }, ...(!isManagedSession(row) ? [{ id: "archive", label: t("menu.archive"), icon: "archive" as const, onSelect: () => archive.mutate(row.id) }] : [])]}>
      <ListRow
        testid="session-row"
        state={row.status}
        title={row.title}
        meta={row.preview ?? (isManagedSession(row) ? t("chat.managed.badge") : null)}
        onOpen={() => assistant.openSession(row.id)}
        trailing={
          <>
            <Lead row={row} />
            {row.status === "waiting" ? <span className="text-sm font-medium text-agent-waiting">{t("switcher.yourAnswer")}</span> : null}
            {row.status === "failed" && state ? <span className="text-sm text-status-danger">{t(state.label)}</span> : null}
            <When row={row} />
          </>
        }
      />
    </ContextMenu>
  );
}

/** The agents' own chats, folded into one row at the top: the person rarely needs them, so they
 *  take one line and leave the page to their own chats. It opens by itself when a search finds
 *  something in them, and otherwise stays as the person left it. */
function AgentChats({ rows, found }: { rows: readonly SessionRow[]; found: boolean }) {
  const fold = useRememberedFold("sessions-agent-chats", false, found);
  if (!rows.length) return null;
  return (
    <section aria-label={t("sessions.agentChats")} data-testid="agent-chats" className="flex flex-col border-b border-line-subtle pb-1">
      {/* One row like any other, that opens the agents' chats under it; no panel of its own. */}
      <Pressable aria-expanded={fold.open} onClick={fold.toggle} className="focus-ring flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left transition-colors duration-fast hover:bg-surface-raised hover:shadow-raised">
        <span className="min-w-0 flex-1 text-md text-ink-primary">{t("sessions.agentChats")}</span>
        <span className="truncate text-sm text-ink-muted">{t("sessions.agentChats.detail", { count: rows.length })}</span>
        <span className="shrink-0 text-ink-muted"><Turn open={fold.open}><Icon name="chevronRight" className="h-3 w-3" /></Turn></span>
      </Pressable>
      {fold.open ? <ul className="flex flex-col">{rows.map((row) => <Session key={row.id} row={row} />)}</ul> : null}
    </section>
  );
}

export function SessionsScreen() {
  const assistant = useAssistant();
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const sessions = useSessions(search);
  const rows = sessions.data?.sessions ?? [];
  const groups = groupSessions(rows);
  const show = (group: keyof typeof groups) => filter === "all" || (filter === "waiting" && group === "waiting");
  // The agents' chats are one folded row above these, not a section of their own.
  const sections: { key: Exclude<keyof typeof groups, "agents">; title: StringKey; tone?: "waiting" }[] = [
    { key: "waiting", title: "sessions.waitingOnYou", tone: "waiting" },
    { key: "today", title: "switcher.today" },
    { key: "earlier", title: "switcher.earlier" },
  ];
  const shown = sections.filter((section) => show(section.key) && groups[section.key].length);
  const agents = filter === "all" ? groups.agents : [];
  return (
    <Page label={t("nav.sessions")}>
      <PageHeader
        title={t("nav.sessions")}
        summary={sessions.data ? [tn("sessions.count", rows.length), groups.waiting.length ? tn("sessions.waitingCount", groups.waiting.length) : null, t("sessions.running", { running: sessions.data.running, limit: sessions.data.limit })].filter(Boolean).join(" · ") : undefined}
        action={<Button variant="primary" onClick={() => assistant.newChat()}><Icon name="newChat" className="h-4 w-4" />{t("sessions.new")}</Button>}
      />
      <PageToolbar
        search={<SearchField label={t("sessions.search")} value={search} onChange={setSearch} />}
        filters={<Segmented hideLabel label={t("sessions.show")} value={filter} onChange={setFilter} options={[{ value: "all", label: t("sessions.filter.all") }, { value: "waiting", label: t("sessions.filter.waiting") }]} />}
      />
      {sessions.isPending ? <Skeleton className="h-6 w-full" /> : null}
      {sessions.isError ? <ErrorState title={t("sessions.error")} onRetry={() => void sessions.refetch()} /> : null}
      {sessions.isSuccess && (rows.length === 0 || (shown.length === 0 && agents.length === 0)) ? <EmptyState icon="sessions" title={t("sessions.empty.title")} description={t("sessions.empty.description")} /> : null}
      <AgentChats rows={agents} found={Boolean(search.trim())} />
      {shown.map((section) => (
        <ListGroup key={section.key} title={t(section.title)} {...(section.tone ? { tone: section.tone } : {})}>
          {groups[section.key].map((row) => <Session key={row.id} row={row} />)}
        </ListGroup>
      ))}
    </Page>
  );
}
