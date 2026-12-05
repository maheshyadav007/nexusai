import { describe, expect, it } from "vitest";
import { modelForDefault } from "../ui/features/settings/modelDefault";

// After Claude was the default, ChatGPT couldn't be made the default again: the page sent Claude's
// model ("haiku") with it, and the backend refused it (2026-12-05).
describe("the model sent with Make default", () => {
  const claude = [{ id: "claude-cli/opus" }, { id: "claude-cli/haiku" }];
  const chatgpt = [{ id: "chatgpt/gpt-6.2-sol" }];

  it("sends none for ChatGPT, which keeps its own choice, whatever the default was", () => {
    expect(modelForDefault("chatgpt", chatgpt, "claude-cli/haiku")).toBeNull();
    expect(modelForDefault("chatgpt", chatgpt, null)).toBeNull();
  });

  it("keeps the model of the provider that already is the default", () => {
    expect(modelForDefault("claude-cli", claude, "claude-cli/haiku")).toBe("haiku");
  });

  it("starts another provider on its first model", () => {
    expect(modelForDefault("claude-cli", claude, "chatgpt/gpt-6.2-sol")).toBe("opus");
    expect(modelForDefault("gemini-cli", [], "chatgpt/gpt-6.2-sol")).toBeNull();
  });
});
