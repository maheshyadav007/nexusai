import { describe, expect, it } from "vitest";
import { threadOfLink } from "../ui/client/notifications";

// Notifications from before senders were kept are muted by their conversation (2026-12-11).
describe("threadOfLink", () => {
  it("finds the conversation a mail notification opens", () => {
    expect(threadOfLink("/mail/thread/42")).toBe(42);
    expect(threadOfLink("/mail/all/7?from=bell")).toBe(7);
  });
  it("finds none for anything else", () => {
    expect(threadOfLink("/backoffice?section=overview")).toBeNull();
    expect(threadOfLink("/mail/priority")).toBeNull();
    expect(threadOfLink(null)).toBeNull();
  });
});
