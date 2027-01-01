import { expect, it } from "vitest";
import { askPlaceholder } from "../ui/features/assistant/askPlaceholder";

// It read "Ask  about your mail" while the name was still loading.
it("never shows a gap where the agent's name goes", () => {
  expect(askPlaceholder("Posty")).toBe("Ask Posty about your mail");
  expect(askPlaceholder("")).toBe("Ask about your mail");
});
