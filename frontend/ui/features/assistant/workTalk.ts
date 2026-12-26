import type { TeamMessage } from "@/ui/client/contracts.generated";

/** One message of a chat, as far as placing what was said on its task needs it. */
export interface TalkTurn {
  role: string;
  origin?: string | null | undefined;
  time: string | null;
  text: string;
}

const squeeze = (text: string) => text.replace(/\s+/g, " ").trim();
// The task keeps the start of a long message, so its start is what's compared (team.SAID_MOST).
const COMPARED = 400;
const start = (text: string) => squeeze(text).slice(0, COMPARED);

/** Where each thing said on a task belongs in its agent's own chat: before the turn it started, or
 *  after the last one. Left out is what the chat shows already: the person's words as their own
 *  message, and a result the agent gave as its answer. */
export function placeTalk(messages: readonly TeamMessage[], turns: readonly TalkTurn[], owner: string): { at: ReadonlyMap<number, readonly TeamMessage[]>; end: readonly TeamMessage[] } {
  const starts = turns.flatMap((turn, index) => (turn.role === "user" && turn.time ? [{ index, time: Date.parse(turn.time) }] : []));
  const typed = new Set(turns.filter((turn) => turn.role === "user" && (turn.origin ?? "person") === "person").map((turn) => start(turn.text)));
  const answers = turns.filter((turn) => turn.role === "assistant").map((turn) => squeeze(turn.text));
  const at = new Map<number, TeamMessage[]>();
  const end: TeamMessage[] = [];
  for (const message of [...messages].sort((a, b) => a.id - b.id)) {
    if (message.kind === "verify" || message.kind === "cancel" || message.sender === "harness") continue;
    if (message.sender === "person" && typed.has(start(message.text))) continue;
    if (message.sender === owner && message.kind === "report" && answers.some((answer) => answer.includes(squeeze(message.text)))) continue;
    const time = Date.parse(message.time);
    const next = starts.find((turn) => turn.time >= time);
    if (!next) end.push(message);
    else at.set(next.index, [...(at.get(next.index) ?? []), message]);
  }
  return { at, end };
}
