/**
 * Text an agent wrote, for places that show it as it is rather than as chat. Citation numbers
 * only mean something in the chat that made them, and source markers are internal, so both go.
 * The backend's markers are `[kind:ref]` with an optional `#page` (`modules/agent/citations.py`).
 */
const CITATION = /\s?\[\d+\]\(#cite-\d+(?:-\d+)?\)/g;
const MARKER = /\s?\[(?:mail|doc|matter|task|reminder):[^\]\s]{1,200}(?:\s+["“][^\]\n]{1,300}["”]\s*)?\]/g;

export const plainText = (text: string): string =>
  text.replace(CITATION, "").replace(MARKER, "").replace(/ +([.,;:!?])/g, "$1").trim();

const BEFORE_STOP = /[ \t]+((?:\[\d+\]\(#cite-\d+(?:-\d+)?\)[ \t]*)+)(?=[.,;:!?])/g;

/** Source numbers right before a full stop or a comma sit against the word, so no gap is left there. */
export const tightCitations = (text: string) => text.replace(BEFORE_STOP, (_, marks: string) => marks.trimEnd());
