import { describe, expect, it } from "vitest";
import { inkFor, splitMentions } from "@/ui/features/assistant/people";

describe("chat people", () => {
  it("gives each person one steady ink", () => {
    expect(inkFor("Arjun Mehta")).toBe(inkFor("Arjun Mehta"));
    expect(new Set(["Arjun", "Neha", "Ravi", "Arun", "Priya", "Mahesh", "Sam"].map(inkFor)).size).toBeGreaterThan(1);
  });

  it("marks @names but not emails or a sentence's full stop", () => {
    expect(splitMentions("@Mahesh, ping @platform-team. Mail a@b.com or @j.doe")).toEqual([
      { text: "@Mahesh", mention: true },
      { text: ", ping ", mention: false },
      { text: "@platform-team", mention: true },
      { text: ". Mail a@b.com or ", mention: false },
      { text: "@j.doe", mention: true },
    ]);
    expect(splitMentions("no names")).toEqual([{ text: "no names", mention: false }]);
  });
});
