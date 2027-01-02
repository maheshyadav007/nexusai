import { expect, it } from "vitest";
import type { UIMessage } from "ai";
import { toBlocks } from "../ui/features/assistant/parts";

it("lists the step that made a picture, and still shows the picture", () => {
  const part = { type: "tool-make_picture", toolCallId: "1", state: "output-available", output: "[doc:u:1]" };
  const blocks = toBlocks({ id: "a", role: "assistant", parts: [part] } as unknown as UIMessage, new Set());
  expect(blocks.map((block) => block.kind)).toEqual(["trace", "card"]);
});
