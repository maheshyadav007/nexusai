import { describe, expect, it } from "vitest";
import type { ShownMessage } from "@/ui/client/contracts.generated";
import { roomTimeline } from "@/ui/features/messages/roomTimeline";

const message = (id: string, at: string, text: string): ShownMessage => ({
  id: Number(id.slice(1)),
  number: Number(id.slice(1)),
  source_message_id: id,
  sender: "Ana",
  sender_id: "u-ana",
  from_me: false,
  sent_at: at,
  edited_at: null,
  deleted: false,
  text,
  kind: "text",
  reply_to: null,
  thread_root: null,
  tags: [],
  reactions: [],
  attachments: [],
  versions: 0,
  meta: {},
});

describe("roomTimeline", () => {
  it("puts the agent's turns among the room's messages by time, without repeating a tag", () => {
    const items = roomTimeline(
      [message("m1", "2026-12-06T09:00:00Z", "first"), message("m2", "2026-12-06T09:02:00Z", "@posty sum up"), message("m3", "2026-12-06T09:10:00Z", "later")],
      [
        { id: "user-1", role: "user", parts: [{ type: "text", text: "@posty sum up" }], metadata: { time: "2026-12-06T09:02:01Z", origin: "room" } },
        { id: "assistant-1", role: "assistant", parts: [{ type: "text", text: "Here's the summary." }], metadata: {} },
        { id: "user-2", role: "user", parts: [{ type: "text", text: "anything urgent?" }], metadata: { time: "2026-12-06T09:20:00Z", origin: "person" } },
      ],
    );
    expect(items.map((item) => (item.kind === "message" ? item.message.text : `${item.who}: ${item.text}`))).toEqual([
      "first",
      "@posty sum up",
      "agent: Here's the summary.",
      "later",
      "you: anything urgent?",
    ]);
  });
});
