/** What the triage card reads from a `record_triage` call, kept apart from the card so it's tested. */
type Input = Record<string, unknown>;

/** How many sender groups a grouped learning run judged; 0 for one email's judgement. */
export function learnedGroups(input: Input): number {
  return Array.isArray(input.groups) ? input.groups.filter((item) => item && typeof item === "object").length : 0;
}

/** What the person is to do and by when, for the card's first line: the first deadline, else the
 * follow-up date. Nothing when there's nothing to do. */
export function nextBy(input: Input): { next: string; by: string } | null {
  const next = typeof input.next_action === "string" ? input.next_action : "";
  if (!next || next === "none") return null;
  const first = Array.isArray(input.deadlines) ? (input.deadlines[0] as Input | undefined) : undefined;
  const due = typeof first?.due === "string" ? first.due : "";
  const follow = typeof input.follow_up_on === "string" ? input.follow_up_on : "";
  return { next, by: due || follow };
}
