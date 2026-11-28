import { describe, expect, it } from "vitest";
import type { Preference } from "../ui/client/contracts.generated";
import { asSave, groupOf, isListed, savedPreference } from "../ui/features/assistant/preference";

const row: Preference = { id: 7, purpose: "brief", instruction: "Deadlines first", status: "active", revision: 2, evidence: ["put deadlines first in my brief"], created: "t", updated: "t" };

describe("instructions", () => {
  it("reads what save_preference saved from its answer", () => {
    expect(savedPreference("Saved instruction 12 for the brief; it applies from the next run.")).toEqual({ id: 12, suggested: false });
    expect(savedPreference("Suggested instruction 3 for Mail agent. It applies only once they keep it.")).toEqual({ id: 3, suggested: true });
    expect(savedPreference("Not saved: there's no instruction 4.")).toBeNull();
    expect(savedPreference(undefined)).toBeNull();
  });

  it("saves a row again with a new status, keeping everything else", () => {
    expect(asSave(row, "retired")).toEqual({ id: 7, revision: 2, purpose: "brief", account: null, sender: null, topic: null, instruction: "Deadlines first", status: "retired", evidence: ["put deadlines first in my brief"], expires_at: null });
  });

  it("groups drafting with mail and lists only what applies or waits", () => {
    expect(groupOf("draft")).toBe("mail");
    expect(groupOf("lead")).toBe("lead");
    expect(isListed({ ...row, status: "proposed" })).toBe(true);
    expect(isListed({ ...row, status: "retired" })).toBe(false);
  });
});
