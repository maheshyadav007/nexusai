import type { MemoryRow, SaveMemory } from "../../client/contracts.generated";

/** The memory a `write_memory` call saved, read from what the tool told the agent:
 * "Saved as memory 12 …", "Changed memory 12 …" or "Kept as a suggestion (memory 12)". */
export function savedPreference(output: unknown): { id: number; suggested: boolean } | null {
  if (typeof output !== "string") return null;
  const saved = /^(?:Saved as|Changed) memory (\d+)\b/.exec(output);
  if (saved) return { id: Number(saved[1]), suggested: false };
  const suggested = /^Kept as a suggestion \(memory (\d+)\)/.exec(output);
  return suggested ? { id: Number(suggested[1]), suggested: true } : null;
}

/** A listed row as the command that saves it again, with a new status. */
export function asSave(item: MemoryRow, status: SaveMemory["status"]): SaveMemory {
  return {
    id: item.id,
    version: item.version,
    kind: item.kind,
    text: item.text,
    agent: item.agent,
    account: item.account ?? null,
    who: item.who ?? [],
    expires_at: item.expires_at ?? null,
    status,
  };
}

/** Whose instructions a row belongs with on Settings › Your agents. Drafting is mail work. */
export type Group = "all" | "lead" | "mail" | "brief";
const GROUP: Record<string, Group> = { session: "lead", mail: "mail", "draft-reply": "mail", "daily-prep": "brief" };
export const groupOf = (agent: string): Group => GROUP[agent] ?? "all";
/** The agent a group's new rows are for. */
export const AGENT_OF: Record<Group, string> = { all: "all", lead: "session", mail: "mail", brief: "daily-prep" };

/** Only instructions that still apply, or wait to be kept, are listed. */
export const isListed = (item: MemoryRow) => item.kind === "instruction" && !item.expired && (item.status === "active" || item.status === "proposed");
