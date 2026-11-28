import { describe, expect, it } from "vitest";
import { typingAt } from "../ui/features/assistant/typing";

describe("/ and @ in the message (item 37)", () => {
  it("opens for the word at the cursor, anywhere in the message", () => {
    expect(typingAt("/", 1)).toEqual({ sign: "/", word: "", start: 0 });
    const text = "Turn this into the weekly status /wee";
    expect(typingAt(text, text.length)).toEqual({ sign: "/", word: "wee", start: text.length - 4 });
    expect(typingAt("What does @Plan", 15)).toEqual({ sign: "@", word: "Plan", start: 10 });
  });

  it("stays shut for paths, addresses and finished words", () => {
    expect(typingAt("docs/remember", 13)).toBeNull();
    expect(typingAt("mail priya@example", 18)).toBeNull();
    expect(typingAt("/new and more", 13)).toBeNull();
    // Only up to the cursor counts.
    expect(typingAt("/new and more", 2)).toEqual({ sign: "/", word: "n", start: 0 });
  });
});
