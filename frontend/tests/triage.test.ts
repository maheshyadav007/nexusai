import { describe, expect, it } from "vitest";
import { learnedGroups, nextBy } from "../ui/features/assistant/triage";

describe("the triage card", () => {
  it("treats a grouped learning run as one line, not an empty card", () => {
    expect(learnedGroups({ groups: [{ id: 1 }, { id: 2 }, { id: 3 }] })).toBe(3);
    expect(learnedGroups({ summary: "An invoice", category: "Bills" })).toBe(0);
  });

  it("says what to do by the first deadline, else the follow-up date", () => {
    expect(nextBy({ next_action: "do", deadlines: [{ what: "Sheets", due: "2026-11-27" }], follow_up_on: "2026-12-01" })).toEqual({ next: "do", by: "2026-11-27" });
    expect(nextBy({ next_action: "reply", follow_up_on: "2026-12-01" })).toEqual({ next: "reply", by: "2026-12-01" });
    expect(nextBy({ next_action: "read" })).toEqual({ next: "read", by: "" });
    expect(nextBy({ next_action: "none", deadlines: [{ due: "2026-11-27" }] })).toBeNull();
  });
});
