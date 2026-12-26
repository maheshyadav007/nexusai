import type { UIMessage } from "ai";
import type { SessionLine } from "@/ui/client/contracts.generated";
import { factsOf } from "./parts";

export interface PlacedLines {
  /** Before a message, after one, right after one tool call, and at the end of the chat. */
  before: ReadonlyMap<number, readonly SessionLine[]>;
  after: ReadonlyMap<number, readonly SessionLine[]>;
  calls: ReadonlyMap<string, readonly SessionLine[]>;
  end: readonly SessionLine[];
}

/** Where each line about a session stands: at the turn and the tool call it was saved with. What the
 *  chat's agent hasn't heard yet, or answers in a turn that isn't here yet, is last. */
export function placeLines(lines: readonly SessionLine[], messages: readonly UIMessage[]): PlacedLines {
  const before = new Map<number, SessionLine[]>();
  const after = new Map<number, SessionLine[]>();
  const calls = new Map<string, SessionLine[]>();
  const end: SessionLine[] = [];
  const put = <K>(map: Map<K, SessionLine[]>, key: K, line: SessionLine) => void map.set(key, [...(map.get(key) ?? []), line]);
  const here = new Set(messages.flatMap((message) => message.parts.flatMap((part) => ("toolCallId" in part ? [part.toolCallId] : []))));
  const turns = messages.flatMap((message, index) => { const { turn } = factsOf(message); return message.role === "assistant" && turn !== undefined ? [{ turn, index }] : []; });
  for (const line of [...lines].sort((a, b) => a.id - b.id)) {
    const turn = line.turn ?? null;
    if (turn === null) { end.push(line); continue; }
    if (here.has(line.place ?? "")) { put(calls, line.place!, line); continue; }
    const at = turns.find((one) => one.turn === turn);
    if (at) { put(line.place === "start" ? before : after, at.index, line); continue; }
    const earlier = turns.findLast((one) => one.turn < turn);
    if (!turns.some((one) => one.turn > turn)) end.push(line);
    else if (earlier) put(after, earlier.index, line);
    else put(before, 0, line);
  }
  return { before, after, calls, end };
}

const BACK = new Set<SessionLine["kind"]>(["finished", "failed", "stopped"]);

/** Agents that answered together are one group; everything else is a line of its own. */
export function groupLines(lines: readonly SessionLine[]): SessionLine[][] {
  const groups: SessionLine[][] = [];
  const joins = (line: SessionLine) => line.work === "agent" && BACK.has(line.kind);
  for (const line of lines) {
    const last = groups.at(-1);
    if (last && joins(line) && joins(last[0]!)) {
      // Its newest answer speaks for it.
      const same = last.findIndex((one) => one.ref === line.ref);
      if (same < 0) last.push(line);
      else last[same] = line;
    } else groups.push([line]);
  }
  return groups;
}
