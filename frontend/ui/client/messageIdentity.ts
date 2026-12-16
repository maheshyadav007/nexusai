/** A readable Matrix handle for display. Identity keys and requests always use the full ID. */
export function participantHandle(id: string): string {
  return /^(@[^:]+):[^\s]+$/.exec(id)?.[1] ?? id;
}

export interface VerifiedMention {
  source_person_id: string;
  display_name?: string;
}

export interface MentionPart {
  text: string;
  userId?: string;
}

/** Locate only exact ID tokens backed by a structured mention. Names never establish identity. */
export function inlineMentions(text: string, mentions: readonly VerifiedMention[]): MentionPart[] {
  const aliases = new Map<string, Map<string, VerifiedMention>>();
  for (const mention of mentions) {
    for (const alias of new Set([mention.source_person_id, participantHandle(mention.source_person_id)])) {
      if (!alias.startsWith("@")) continue;
      const users = aliases.get(alias) ?? new Map<string, VerifiedMention>();
      users.set(mention.source_person_id, mention);
      aliases.set(alias, users);
    }
  }
  // Identical local handles on different servers must not be conflated.
  const verified = new Map([...aliases].filter(([, users]) => users.size === 1).map(([alias, users]) => [alias, [...users.values()][0]!]));
  if (!verified.size) return [{ text }];
  const escaped = [...verified.keys()].sort((a, b) => b.length - a.length).map((value) => value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const tokens = new RegExp(`(^|[^\\p{L}\\p{N}_.@:/+=-])(${escaped.join("|")})(?=$|[^\\p{L}\\p{N}_.@:/+=-])`, "gu");
  const parts: MentionPart[] = [];
  let offset = 0;
  for (const match of text.matchAll(tokens)) {
    const start = match.index + match[1]!.length;
    if (start > offset) parts.push({ text: text.slice(offset, start) });
    const mention = verified.get(match[2]!)!;
    const name = mention.display_name?.trim();
    parts.push({ text: name && name !== mention.source_person_id ? `@${name.replace(/^@/, "")}` : participantHandle(mention.source_person_id), userId: mention.source_person_id });
    offset = start + match[2]!.length;
  }
  if (offset < text.length) parts.push({ text: text.slice(offset) });
  return parts.length ? parts : [{ text }];
}
