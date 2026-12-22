import { describe, expect, it } from "vitest";
import type { UIMessage } from "ai";
import type { ShownMessage } from "@/ui/client/contracts.generated";
import { askAbout, placeRoomMessages, roomAsChat, startedInRoom } from "@/ui/features/assistant/RoomMessages";

const room = (id: number, at: string, text = `m${id}`, extra: Partial<ShownMessage> = {}): ShownMessage => ({
  id,
  number: id,
  source_message_id: `s${id}`,
  sender: "Ana Kim",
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
  versions: 1,
  meta: {},
  seen: true,
  ...extra,
});

const chat = (id: string, role: "user" | "assistant", time: string | null, origin?: string): UIMessage => ({
  id,
  role,
  parts: [{ type: "text", text: id }],
  metadata: { ...(time ? { time } : {}), ...(origin ? { origin } : {}) },
}) as UIMessage;

describe("placeRoomMessages", () => {
  it("puts each room message before the first chat message after it, and the rest at the end", () => {
    const messages = [room(1, "2026-12-06T09:00:00Z"), room(2, "2026-12-06T09:05:00Z"), room(3, "2026-12-06T10:00:00Z")];
    const turns = [chat("ask", "user", "2026-12-06T09:30:00Z"), chat("answer", "assistant", null)];
    const placed = placeRoomMessages(messages, turns);
    expect(placed.before.get(0)?.map((m) => m.id)).toEqual([1, 2]);
    // The answer takes its ask's time, so nothing lands between them.
    expect(placed.before.get(1)).toBeUndefined();
    expect(placed.after.map((m) => m.id)).toEqual([3]);
  });

  it("shows a room with no chat yet as all room messages", () => {
    const placed = placeRoomMessages([room(1, "2026-12-06T09:00:00Z")], []);
    expect(placed.after.map((m) => m.id)).toEqual([1]);
  });

  it("knows a turn a tag in the room started", () => {
    expect(startedInRoom(chat("tag", "user", "2026-12-06T09:00:00Z", "room"))).toBe(true);
    expect(startedInRoom(chat("named", "user", "2026-12-06T09:00:00Z", "mention"))).toBe(true);
    expect(startedInRoom(chat("typed", "user", "2026-12-06T09:00:00Z"))).toBe(false);
  });
});

describe("askAbout", () => {
  it("quotes the message with who wrote it, every line", () => {
    expect(askAbout(room(1, "2026-12-06T09:00:00Z", "PR #482\nplease review"))).toBe("> Ana Kim: PR #482\n> please review\n\n");
  });
});

describe("roomAsChat", () => {
  const text = (message: ReturnType<typeof roomAsChat>) => (message.parts[0] as { text: string }).text;

  it("shows a reply as the quote of what it answers, then its own words", () => {
    const asked = room(1, "2026-12-06T09:00:00Z", "PR #482?");
    const reply = room(2, "2026-12-06T09:05:00Z", "On it", { from_me: true, reply_to: "s1" });
    const shown = roomAsChat(reply, asked);
    expect(shown.role).toBe("user");
    expect(text(shown)).toBe("> Ana Kim: PR #482?\n\nOn it");
    expect((shown.metadata as { time: string }).time).toBe("2026-12-06T09:05:00Z");
  });

  it("says a deleted message was deleted, and lists files under the words", () => {
    expect(text(roomAsChat(room(3, "2026-12-06T09:00:00Z", "secret", { deleted: true }), undefined))).toBe("This message was deleted");
    const withFile = room(4, "2026-12-06T09:00:00Z", "Logs", { attachments: [{ name: "log.txt", mime: "text/plain", size: 10, url: "", local_path: "", thumbnail: "", duration: null }] });
    expect(text(roomAsChat(withFile, undefined))).toBe("Logs\nFile: log.txt");
  });
});
