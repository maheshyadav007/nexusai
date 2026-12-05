import { describe, expect, it } from "vitest";
import { nextChatStep } from "../ui/features/assistant/chatToggle";

// The double tap puts the chat away and brings it back as it was (2026-12-05).
describe("double tap on the chat", () => {
  it("puts the panel away, and brings the panel back", () => {
    const away = nextChatStep({ open: true, fullPage: null, shown: null });
    expect(away).toEqual({ minimise: { panel: true } });
    expect(nextChatStep({ open: false, fullPage: null, shown: { panel: true } })).toEqual({ restore: { panel: true } });
  });

  it("puts a full-page chat away, and brings that same page back", () => {
    const page = "/agent/sessions/42?view=full";
    expect(nextChatStep({ open: false, fullPage: page, shown: null })).toEqual({ minimise: { page } });
    expect(nextChatStep({ open: false, fullPage: null, shown: { page } })).toEqual({ restore: { page } });
  });

  it("opens the panel when it was never put away", () => {
    expect(nextChatStep({ open: false, fullPage: null, shown: null })).toEqual({ restore: { panel: true } });
  });
});
