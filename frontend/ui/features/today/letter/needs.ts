import type { BriefLine, BriefSections, MatterRow } from "@/ui/client/contracts.generated";
import type { Todo } from "@/ui/client/todos";
import { isLate } from "@/ui/client/todos";
import type { DayItem } from "@/ui/features/agent/routines/dayView";

/** One thing that needs the person: a line of the brief, a routine that stopped, or a to-do. */
export type Need = { key: string } & ({ kind: "line"; line: BriefLine } | { kind: "routine"; item: DayItem } | { kind: "todo"; todo: Todo });

/** A line's words as they're read aloud: no bold marks and no source numbers. */
export const plainOf = (text: string) => text.replace(/\s*\[\d+\](\(#cite-\d+\))?|\*\*/g, "").trim();

export const CLOSED: ReadonlySet<string> = new Set(["done", "dismissed"]);
// Where a routine that stopped comes in: after what matters most, and still among the first few.
const ROUTINES_AT = 3;

/** Without a brief yet, what waits on the person stands in for its lines. */
const linesOf = (sections: BriefSections | null | undefined, matters: readonly MatterRow[]): BriefLine[] =>
  sections ? [...(sections.lead ?? []), ...(sections.new ?? []), ...(sections.open ?? [])] : matters.filter((row) => row.state === "waiting_on_you").map((row) => ({ text: row.title, matter: row.id }));

/** The one list. A to-do shows once: with its matter's line, in the day at its time, or here when
 *  it's late or for any time today. */
export function needsOf({ sections, matters, stopped, todos, now }: { sections: BriefSections | null | undefined; matters: readonly MatterRow[]; stopped: readonly DayItem[]; todos: readonly Todo[]; now: string }): Need[] {
  const lines = linesOf(sections, matters);
  const told = new Set(lines.map((line) => line.matter));
  const inside = new Set(matters.filter((row) => told.has(row.id)).flatMap((row) => (row.work ?? []).map((work) => `${work.kind}-${work.id}`)));
  const needs: Need[] = lines.map((line, index) => ({ kind: "line", key: `line-${line.matter ?? "x"}-${index}`, line }));
  needs.splice(ROUTINES_AT, 0, ...stopped.map((item): Need => ({ kind: "routine", key: item.key, item })));
  const loose = todos.filter((todo) => !inside.has(todo.key) && (isLate(todo, now) || todo.time === null));
  return [...needs, ...loose.map((todo): Need => ({ kind: "todo", key: todo.key, todo }))];
}

/** How many still need the person: not what's finished, nor what waits on someone else. */
export function countOf(needs: readonly Need[], matters: readonly MatterRow[]): number {
  const others = new Set(matters.filter((row) => row.state === "waiting_on_others").map((row) => row.id));
  return needs.filter((need) => need.kind !== "line" || (!CLOSED.has(need.line.mark ?? "") && !others.has(need.line.matter ?? -1))).length;
}

/** The first few, what "more" opens, and what's past an opened list's end. One hidden line would
 *  take the line that hides it. */
export function planOf<T>(rows: readonly T[], shown: number, opened: number): { first: readonly T[]; rest: readonly T[]; beyond: readonly T[] } {
  const cut = rows.length - shown > 1 ? shown : rows.length;
  return { first: rows.slice(0, cut), rest: rows.slice(cut, Math.max(cut, opened)), beyond: rows.slice(Math.max(cut, opened)) };
}
