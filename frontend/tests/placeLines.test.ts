import type { UIMessage } from "ai";
import { describe, expect, it } from "vitest";
import type { SessionLine } from "@/ui/client/contracts.generated";
import { groupLines, placeLines } from "@/ui/features/assistant/placeLines";

const line = (id: number, more: Partial<SessionLine>): SessionLine => ({ id, kind: "finished", work: "agent", ref: id, title: `Work ${id}`, time: "", turn: 1, place: "end", ...more }) as SessionLine;
const answer = (turn: number, ...calls: string[]): UIMessage => ({ id: `a${turn}`, role: "assistant", metadata: { turn }, parts: calls.map((toolCallId) => ({ type: "tool-team_assign", toolCallId, state: "output-available", input: {}, output: "" }) as unknown as UIMessage["parts"][number]) });
const person = (id: string): UIMessage => ({ id, role: "user", parts: [{ type: "text", text: id }] });
const ids = (list: readonly SessionLine[] | undefined) => (list ?? []).map((one) => one.id);

describe("where a session's lines stand in the chat it came from", () => {
  // Turn 3 failed before it said anything, so it has no message.
  const messages = [person("one"), answer(1, "call"), person("two"), answer(2), person("three"), person("four"), answer(4)];

  it("is at the call that started it, before the words about it, or after its turn, in order", () => {
    const placed = placeLines([line(4, { turn: 2 }), line(1, { kind: "started", place: "call" }), line(3, { turn: 2, place: "start" }), line(2, { turn: 1 }), line(5, { turn: 2 })], messages);
    expect(ids(placed.calls.get("call"))).toEqual([1]);
    expect(ids(placed.after.get(1))).toEqual([2]);
    expect(ids(placed.before.get(3))).toEqual([3]);
    expect(ids(placed.after.get(3))).toEqual([4, 5]);
    expect(placed.end).toEqual([]);
  });

  it("is never lost: last while unheard or its turn is still to come, else after the turn before", () => {
    const placed = placeLines([line(1, { turn: null }), line(2, { turn: 9, place: "start" }), line(3, { turn: 3 }), line(4, { turn: 0 }), line(5, { turn: 1, place: "gone" })], messages);
    expect(ids(placed.end)).toEqual([1, 2]);
    expect(ids(placed.after.get(3))).toEqual([3]);
    expect(ids(placed.before.get(0))).toEqual([4]);
    expect(ids(placed.after.get(1))).toEqual([5]);
    expect(ids(placeLines([line(1, {})], []).end)).toEqual([1]);
  });

  it("puts agents that answered together under one curve, and keeps everything else apart", () => {
    const groups = groupLines([line(1, { kind: "started" }), line(2, {}), line(3, { kind: "failed" }), line(4, { ref: 2 }), line(5, { kind: "asked" }), line(6, {}), line(7, { work: "task" }), line(8, { work: "task" })]);
    expect(groups.map(ids)).toEqual([[1], [4, 3], [5], [6], [7], [8]]);
  });
});
