import { describe, expect, it } from "vitest";
import type { MemoryRow } from "../ui/client/contracts.generated";
import { asSave, groupOf, isListed, savedPreference } from "../ui/features/assistant/preference";

const row: MemoryRow = { id: 7, version: 2, kind: "instruction", text: "Deadlines first", source: "Posty", status: "active", agent: "daily-prep", who: [], evidence: ["put deadlines first in my brief"], created: "t", updated: "t" };

describe("instructions", () => {
  it("reads what write_memory saved from its answer", () => {
    expect(savedPreference("Saved as memory 12 in the brief; it applies from the next run.")).toEqual({ id: 12, suggested: false });
    expect(savedPreference("Changed memory 5 in Mail agent. Tell them in a few words.")).toEqual({ id: 5, suggested: false });
    expect(savedPreference("Kept as a suggestion (memory 3); it isn't used until they confirm it.")).toEqual({ id: 3, suggested: true });
    expect(savedPreference("Noted as memory 7, used from the next chat. No need to mention it.")).toEqual({ id: 7, suggested: false, found: true });
    expect(savedPreference("Changed memory 7, used from the next chat. No need to mention it.")).toEqual({ id: 7, suggested: false, found: true });
    expect(savedPreference("Already known as memory 7. Carry on.")).toBeNull();
    expect(savedPreference("Not done: there's no memory 4.")).toBeNull();
    expect(savedPreference(undefined)).toBeNull();
  });

  it("saves a row again with a new status, keeping everything else", () => {
    expect(asSave(row, "declined")).toEqual({ id: 7, version: 2, kind: "instruction", text: "Deadlines first", agent: "daily-prep", account: null, who: [], expires_at: null, status: "declined" });
  });

  it("groups drafting with mail and lists only instructions that apply or wait", () => {
    expect(groupOf("draft-reply")).toBe("mail");
    expect(groupOf("session")).toBe("lead");
    expect(groupOf("all")).toBe("all");
    expect(isListed({ ...row, status: "proposed" })).toBe(true);
    expect(isListed({ ...row, status: "declined" })).toBe(false);
    expect(isListed({ ...row, kind: "fact" })).toBe(false);
  });
});
