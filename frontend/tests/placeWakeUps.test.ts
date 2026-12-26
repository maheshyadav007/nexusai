import type { UIMessage } from "ai";
import { describe, expect, it } from "vitest";
import type { WakeUp } from "../ui/client/contracts.generated";
import { placeWakeUps } from "../ui/features/assistant/placeWakeUps";

const wakeup = (id: number, set_in_turn: number | null, status: WakeUp["status"] = "waiting"): WakeUp => ({ id, session: "chat", title: `Part ${id}`, purpose: `Part ${id}`, due: "2026-12-22T09:00:00+00:00", set_by: "person", set_at: "", set_in_turn, status, late: false, error: null, turn: null });
const said = (role: "user" | "assistant", metadata: Record<string, unknown> = {}): UIMessage => ({ id: `${role}-${JSON.stringify(metadata)}`, role, parts: [], metadata });
const ids = (list: readonly WakeUp[] | undefined) => (list ?? []).map((one) => one.id);

describe("where a wake-up's marker goes", () => {
  it("after the answer it was set in, and at the end while that isn't here", () => {
    const { after, end } = placeWakeUps([wakeup(1, 5), wakeup(2, 9), wakeup(3, null)], [said("user"), said("assistant", { turn: 5 }), said("user"), said("assistant", { turn: 7 })]);
    expect(ids(after.get(1))).toEqual([1]);
    expect(ids(end)).toEqual([2, 3]);
  });
  it("after the answer that replaced the one it was set in", () => {
    expect(ids(placeWakeUps([wakeup(1, 5)], [said("user"), said("assistant", { turn: 6 })]).after.get(1))).toEqual([1]);
  });
  it("once it ran, only at its latest run", () => {
    const messages = [said("assistant", { turn: 5 }), said("user", { wakeup: 1 }), said("assistant", { turn: 6 }), said("user", { wakeup: 1 })];
    const { at, after, end } = placeWakeUps([wakeup(1, 5, "done")], messages);
    expect([...at.keys()]).toEqual([3]);
    expect([after.size, end.length]).toEqual([0, 0]);
  });
});
