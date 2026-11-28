import type { Preference, SavePreference } from "../../client/contracts.generated";

/** The instruction a `save_preference` call saved, read from what the tool told the agent:
 * "Saved instruction 12 …" or "Suggested instruction 12 …". Nothing for "Not saved". */
export function savedPreference(output: unknown): { id: number; suggested: boolean } | null {
  const match = typeof output === "string" ? /^(Saved|Suggested) instruction (\d+)\b/.exec(output) : null;
  return match ? { id: Number(match[2]), suggested: match[1] === "Suggested" } : null;
}

/** A listed instruction as the command that saves it again, with a new status. */
export function asSave(item: Preference, status: SavePreference["status"]): SavePreference {
  return {
    id: item.id,
    revision: item.revision,
    purpose: item.purpose,
    account: item.account ?? null,
    sender: item.sender ?? null,
    topic: item.topic ?? null,
    instruction: item.instruction,
    status,
    evidence: item.evidence ?? [],
    expires_at: item.expires_at ?? null,
  };
}

/** Whose instructions a row belongs with on Settings › Your agents. Drafting is mail work. */
export type Group = "all" | "lead" | "mail" | "brief";
export const groupOf = (purpose: Preference["purpose"]): Group => (purpose === "draft" ? "mail" : purpose);

/** Only what still applies, or waits to be kept, is listed. */
export const isListed = (item: Preference) => item.status === "active" || item.status === "proposed";
