// A / or @ word being typed where the cursor is: at the start, or after a space.
const TYPING = /(^|\s)([/@])([^\s/@]*)$/;

export interface Typing {
  sign: "/" | "@";
  word: string;
  /** Where the / or @ sits, so picking replaces just that word. */
  start: number;
}

export function typingAt(value: string, caret: number): Typing | null {
  const found = TYPING.exec(value.slice(0, caret));
  if (!found) return null;
  return { sign: found[2] as "/" | "@", word: found[3] ?? "", start: caret - (found[3] ?? "").length - 1 };
}
