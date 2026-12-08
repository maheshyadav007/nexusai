/** The five steady inks for people's names in a chat, from the theme's chat colours. */
const INKS = ["text-chat-one", "text-chat-two", "text-chat-three", "text-chat-four", "text-chat-five"] as const;

/** The same person always gets the same ink, in every room and after a reload. */
export function inkFor(person: string): (typeof INKS)[number] {
  let hash = 0;
  for (const char of person) hash = (hash * 31 + char.codePointAt(0)!) | 0;
  return INKS[Math.abs(hash) % INKS.length]!;
}

// An @name starts a word (not an email's @) and may hold dots inside it, not at its end.
const MENTION = /(?<![\p{L}\p{N}_.@])@[\p{L}\p{N}_-]+(?:\.[\p{L}\p{N}_-]+)*/gu;

/** Text split into plain runs and @names, in order, so the names can be marked. */
export function splitMentions(text: string): { text: string; mention: boolean }[] {
  const parts: { text: string; mention: boolean }[] = [];
  let at = 0;
  for (const found of text.matchAll(MENTION)) {
    if (found.index > at) parts.push({ text: text.slice(at, found.index), mention: false });
    parts.push({ text: found[0], mention: true });
    at = found.index + found[0].length;
  }
  if (at < text.length) parts.push({ text: text.slice(at), mention: false });
  return parts;
}
