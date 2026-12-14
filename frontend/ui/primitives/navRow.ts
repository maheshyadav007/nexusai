// One sidebar row (a step smaller than menu rows, text-sm) for every kind: pages, mail folders, the AI's folders. Words sit pressed into
// the desk in full ink; the chosen row gets the ink wash (ActiveMark), the hovered one a lighter one.
export const NAV_ROW = `focus-ring press press-text relative flex items-center gap-3 px-3 py-2 text-sm rounded-md text-ink-primary transition-colors duration-fast`;

export function navRowState(active: boolean): string {
  return active ? "font-medium" : "hover:bg-hover";
}

/** The chosen row lifts a little off the desk: a light raised surface, never the pastel (2026-12 look). */
export const NAV_ACTIVE = "absolute inset-0 rounded-md bg-surface-raised shadow-raised";

/** A folder holding others is one row. Clicking it while elsewhere opens it and unfolds it (if
 *  folded); clicking it again while it's open folds or unfolds it. */
export function clickTogglesFold(active: boolean, open: boolean): boolean {
  return active || !open;
}
