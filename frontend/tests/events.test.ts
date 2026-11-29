import { describe, expect, it } from "vitest";
import { INVALIDATES } from "../ui/client/invalidates";

describe("what an event refreshes", () => {
  // Bug, 2026-11-29: after a connector was fixed, "Other connectors: 1 of 5 need a look" stayed on
  // Today and in the island, which read the cockpit, until something else refreshed it.
  it("refreshes the health line when a connector or plugin changes", () => {
    expect(INVALIDATES["connectors.changed"]).toContain("cockpit");
    expect(INVALIDATES["plugins.changed"]).toContain("cockpit");
  });
});
