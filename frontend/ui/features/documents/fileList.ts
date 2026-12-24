import type { DocumentRow } from "@/ui/client/contracts.generated";

/** "Offsite plan.docx" as its name and its type: "Offsite plan" and "DOCX". */
export function nameAndType(name: string): { name: string; type: string } {
  const found = /^(.*[^.\s])\.([\p{L}\p{N}]{1,5})$/u.exec(name);
  return found ? { name: found[1] ?? name, type: (found[2] ?? "").toLocaleUpperCase() } : { name, type: "" };
}

export interface FileSection {
  /** today, week, or a month such as 2026-12. */
  id: string;
  /** The first of the month, for a month. */
  month: Date | null;
  rows: DocumentRow[];
}

/** Newest first: today, the rest of this week (from Monday), then month by month. */
export function sectionsOf(rows: readonly DocumentRow[], now: number): FileSection[] {
  const today = new Date(now);
  const midnight = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
  const monday = new Date(today.getFullYear(), today.getMonth(), today.getDate() - ((today.getDay() + 6) % 7)).getTime();
  const sections = new Map<string, FileSection>();
  for (const row of rows) {
    const date = new Date(row.date);
    const time = date.getTime();
    const id = time >= midnight ? "today" : time >= monday ? "week" : `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
    const section = sections.get(id) ?? { id, month: id === "today" || id === "week" ? null : new Date(date.getFullYear(), date.getMonth(), 1), rows: [] };
    section.rows.push(row);
    sections.set(id, section);
  }
  return [...sections.values()];
}

/** What a search looks for in a text, as the backend does: the words together, else each of them. */
export function wordsIn(text: string, query: string): [number, number][] {
  const words = query.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  if (!words.length) return [];
  const low = text.toLowerCase();
  // A letter that grows in lower case would move every place after it.
  if (low.length !== text.length) return [];
  const every = (word: string) => {
    const found: [number, number][] = [];
    for (let at = low.indexOf(word); at >= 0; at = low.indexOf(word, at + word.length)) found.push([at, at + word.length]);
    return found;
  };
  const whole = every(query.trim().replace(/^"|"$/g, "").toLowerCase());
  if (whole.length) return whole;
  const merged: [number, number][] = [];
  for (const [from, to] of words.flatMap(every).sort((a, b) => a[0] - b[0])) {
    const last = merged.at(-1);
    if (last && from <= last[1]) last[1] = Math.max(last[1], to);
    else merged.push([from, to]);
  }
  return merged;
}
