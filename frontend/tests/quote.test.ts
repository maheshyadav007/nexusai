import { describe, expect, it } from "vitest";
import { approvalCall, saidNotDone, splitQuote } from "../ui/features/assistant/parts";

describe("splitQuote", () => {
  it("separates the quoted lines a message opens with", () => {
    expect(splitQuote("> The PLM release moves.\n>\n> QA signs off.\n\nWhat changes?")).toEqual({ quote: "The PLM release moves.\n\nQA signs off.", rest: "What changes?" });
  });

  it("leaves other messages alone, even with a > further in", () => {
    expect(splitQuote("Is 3 > 2?\n> not a quote")).toEqual({ quote: null, rest: "Is 3 > 2?\n> not a quote" });
    expect(splitQuote(">not quoted")).toEqual({ quote: null, rest: ">not quoted" });
  });
});

describe("saidNotDone", () => {
  // Bug: the result card treated only "Not allowed" as not done, so a task the tool refused
  // ("Not done, wrong arguments: …") showed as done.
  it("reads every refusal as not done, whatever its cause", () => {
    expect(saidNotDone("Not done, wrong arguments: the date can't be read.")).toBe(true);
    expect(saidNotDone("Not allowed: turned off in Settings.")).toBe(true);
    expect(saidNotDone("Added 'Call Priya' for Friday.")).toBe(false);
    expect(saidNotDone(undefined)).toBe(false);
  });
});

describe("approvalCall", () => {
  it("puts an approval asked from inside a tool at that tool's call", () => {
    expect(approvalCall("call_42#skill")).toBe("call_42");
    expect(approvalCall("call_42")).toBe("call_42");
  });
});
