import { describe, expect, it } from "vitest";
import type { UIMessage } from "ai";
import { roomReplyNeedsAttention } from "@/ui/features/assistant/parts";

const message = (parts: unknown[]): UIMessage => ({ id: "answer", role: "assistant", parts }) as UIMessage;

describe("room reply visibility", () => {
  it("keeps unanswered questions and tool decisions visible even with a finished text answer", () => {
    for (const name of ["ask_user", "send_mail", "run_command"]) {
      expect(roomReplyNeedsAttention(message([{ type: "text", text: "Here is the plan" }, { type: `tool-${name}`, state: "input-available" }]))).toBe(true);
    }
  });
  it("keeps run errors, refused work and failed tool calls visible", () => {
    expect(roomReplyNeedsAttention(message([{ type: "data-error", data: { text: "Disconnected" } }]))).toBe(true);
    for (const state of ["output-error", "output-denied"]) {
      expect(roomReplyNeedsAttention(message([{ type: "tool-send_mail", state }]))).toBe(true);
    }
    expect(roomReplyNeedsAttention(message([{ type: "tool-send_mail", state: "output-available", output: "Not done: permission required" }]))).toBe(true);
  });
  it("allows successful research and answered questions to fold", () => {
    expect(roomReplyNeedsAttention(message([{ type: "tool-ask_user", state: "output-available", output: "They answered: Monday" }, { type: "tool-search", state: "output-available", output: "Three sources" }, { type: "text", text: "The findings" }]))).toBe(false);
  });
});
