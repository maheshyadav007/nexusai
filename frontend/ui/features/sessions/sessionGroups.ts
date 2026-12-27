import type { SessionRow } from "@/ui/client/contracts.generated";
import { isManagedSession } from "@/ui/client/sessions";

export interface SessionGroups {
  waiting: SessionRow[];
  agents: SessionRow[];
  pinned: SessionRow[];
  today: SessionRow[];
  yesterday: SessionRow[];
  earlier: SessionRow[];
  /** Subagents' chats and long tasks' own chats, by the chat that gave them the work. They're
   *  shown under it, not as chats of their own (SUBAGENTS_RESEARCH_MESSAGES_PLAN A6). */
  children: Record<string, SessionRow[]>;
}

/** One way to sort conversations, for the switcher and the Sessions page alike: what waits on
 * the person first, then the agents' own chats, the pinned ones, then the rest by day. Newest first within each.
 * A chat that waits on the person stays on top even when it belongs under another. */
export function groupSessions(rows: readonly SessionRow[], now = new Date()): SessionGroups {
  const dayStart = new Date(now);
  dayStart.setHours(0, 0, 0, 0);
  const dayBefore = new Date(dayStart);
  dayBefore.setDate(dayBefore.getDate() - 1);
  const groups: SessionGroups = { waiting: [], agents: [], pinned: [], today: [], yesterday: [], earlier: [], children: {} };
  const shown = new Set(rows.map((row) => row.id));
  for (const row of rows) {
    const parent = row.parent_session;
    if (row.status === "waiting") groups.waiting.push(row);
    else if (parent && shown.has(parent)) (groups.children[parent] ??= []).push(row);
    else if (isManagedSession(row)) groups.agents.push(row);
    else if (row.pinned) groups.pinned.push(row);
    else if (new Date(row.updated) >= dayStart) groups.today.push(row);
    else if (new Date(row.updated) >= dayBefore) groups.yesterday.push(row);
    else groups.earlier.push(row);
  }
  return groups;
}

/** Every chat under this one, its subagents' subagents too, for counting. */
export function allChildren(groups: SessionGroups, id: string): SessionRow[] {
  const direct = groups.children[id] ?? [];
  return direct.flatMap((row) => [row, ...allChildren(groups, row.id)]);
}
