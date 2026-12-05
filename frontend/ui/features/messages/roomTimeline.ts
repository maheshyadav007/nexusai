import type { ShownMessage } from "@/ui/client/contracts.generated";

/** One line of a room's timeline: a message from the room, or an agent's turn in the room's chat,
 *  which only NexusAI has. */
export type TimelineItem =
  | { kind: "message"; at: string; message: ShownMessage }
  | { kind: "agent"; at: string; id: string; who: "you" | "agent"; text: string };

interface ChatMessage {
  id?: unknown;
  role?: unknown;
  parts?: unknown;
  metadata?: { time?: unknown; origin?: unknown } | null;
}

function textOf(parts: unknown): string {
  if (!Array.isArray(parts)) return "";
  return parts
    .filter((part): part is { type: string; text: string } => typeof part === "object" && part !== null && (part as { type?: unknown }).type === "text" && typeof (part as { text?: unknown }).text === "string")
    .map((part) => part.text)
    .join("")
    .trim();
}

/** The room's messages and the agents' turns, in time order. A turn started by a tag in the room
 *  is that room message already, so only what was typed in NexusAI and what the agents said are
 *  added; an answer takes the time of the ask before it. */
export function roomTimeline(messages: readonly ShownMessage[], chat: readonly unknown[]): TimelineItem[] {
  const items: TimelineItem[] = messages.map((message) => ({ kind: "message", at: message.sent_at, message }));
  let last = "";
  for (const raw of chat) {
    const entry = raw as ChatMessage;
    const time = typeof entry.metadata?.time === "string" ? entry.metadata.time : "";
    if (entry.role === "user") {
      last = time || last;
      if (entry.metadata?.origin === "room") continue;
      const text = textOf(entry.parts);
      if (text) items.push({ kind: "agent", at: last, id: String(entry.id), who: "you", text });
    } else if (entry.role === "assistant") {
      const text = textOf(entry.parts);
      if (text) items.push({ kind: "agent", at: last, id: String(entry.id), who: "agent", text });
    }
  }
  // Stable: an ask and its answer keep their order when they share a time.
  return items.map((item, index) => ({ item, index })).sort((a, b) => (a.item.at < b.item.at ? -1 : a.item.at > b.item.at ? 1 : a.index - b.index)).map(({ item }) => item);
}
