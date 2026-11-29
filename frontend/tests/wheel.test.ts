import { describe, expect, it } from "vitest";
import { notchTo } from "../ui/primitives/Wheel";

describe("a mouse wheel's notch on a Wheel", () => {
  it("moves one row from the chosen one", () => {
    expect(notchTo({ ahead: -1, chosen: 0, last: 9, since: 1000, by: 1 })).toBe(1);
    expect(notchTo({ ahead: -1, chosen: 3, last: 9, since: 1000, by: -1 })).toBe(2);
  });
  it("counts on from quick notches before the chosen row catches up", () => {
    expect(notchTo({ ahead: 2, chosen: 1, last: 9, since: 50, by: 1 })).toBe(3);
  });
  it("stays at either end", () => {
    expect(notchTo({ ahead: -1, chosen: 0, last: 9, since: 1000, by: -1 })).toBeNull();
    expect(notchTo({ ahead: -1, chosen: 9, last: 9, since: 1000, by: 1 })).toBeNull();
  });
  // The bug (2026-11-29): a notch while the list was loading left `ahead` at -1, so the next
  // notches counted from there and opened the first matter instead of the second.
  it("does nothing while the list is empty, and later notches count from the chosen row", () => {
    expect(notchTo({ ahead: -1, chosen: -1, last: -1, since: 1000, by: 1 })).toBeNull();
    expect(notchTo({ ahead: -1, chosen: 0, last: 9, since: 50, by: 1 })).toBe(1);
  });
  it("forgets an old count after a pause", () => {
    expect(notchTo({ ahead: 5, chosen: 1, last: 9, since: 1000, by: 1 })).toBe(2);
  });
});
