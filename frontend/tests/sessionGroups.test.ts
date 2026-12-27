import { describe, expect, it } from "vitest";
import type { SessionRow } from "@/ui/client/contracts.generated";
import { allChildren, groupSessions } from "@/ui/features/sessions/sessionGroups";

const now = new Date("2026-12-06T12:00:00");
const row = (id: string, extra: Partial<SessionRow> = {}): SessionRow => ({
  id,
  title: id,
  agent: "session",
  status: "done",
  step: null,
  error: null,
  untrusted: false,
  input_tokens: 0,
  output_tokens: 0,
  created: "2026-12-06T10:00:00",
  updated: "2026-12-06T10:00:00",
  archived: false,
  ...extra,
});

describe("groupSessions", () => {
  it("puts subagents' chats under the chat that gave them the work", () => {
    const groups = groupSessions(
      [row("chat"), row("long", { parent_session: "chat" }), row("part-1", { parent_session: "long" }), row("part-2", { parent_session: "long" })],
      now,
    );
    expect(groups.today.map((r) => r.id)).toEqual(["chat"]);
    expect(groups.children.chat?.map((r) => r.id)).toEqual(["long"]);
    expect(allChildren(groups, "chat").map((r) => r.id)).toEqual(["long", "part-1", "part-2"]);
  });

  it("keeps a subagent that waits on the person on top, and an orphan as its own chat", () => {
    const groups = groupSessions([row("chat"), row("asks", { parent_session: "chat", status: "waiting" }), row("orphan", { parent_session: "gone" })], now);
    expect(groups.waiting.map((r) => r.id)).toEqual(["asks"]);
    expect(groups.today.map((r) => r.id)).toEqual(["chat", "orphan"]);
  });

  it("sorts the rest by day: today, yesterday, then earlier", () => {
    const groups = groupSessions([row("now"), row("late", { updated: "2026-12-05T23:59:00" }), row("early", { updated: "2026-12-05T00:00:00" }), row("before", { updated: "2026-12-04T23:59:00" })], now);
    expect([groups.today, groups.yesterday, groups.earlier].map((rows) => rows.map((r) => r.id))).toEqual([["now"], ["late", "early"], ["before"]]);
  });

  it("keeps pinned chats together, except one that waits on the person", () => {
    const groups = groupSessions([row("old", { pinned: true, updated: "2026-11-01T10:00:00" }), row("asks", { pinned: true, status: "waiting" }), row("chat")], now);
    expect(groups.pinned.map((r) => r.id)).toEqual(["old"]);
    expect(groups.waiting.map((r) => r.id)).toEqual(["asks"]);
    expect([...groups.today, ...groups.earlier].map((r) => r.id)).toEqual(["chat"]);
  });
});
