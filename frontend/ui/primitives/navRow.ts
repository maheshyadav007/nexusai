// One sidebar row for every kind: pages, mail folders, the AI's folders. Words sit pressed into
// the desk in full ink; the chosen row gets the ink wash (ActiveMark), the hovered one a lighter one.
export const NAV_ROW = "focus-ring press press-text relative flex items-center gap-2 rounded-md px-2 py-px text-md text-ink-primary transition-colors duration-fast";

export function navRowState(active: boolean): string {
  return active ? "font-medium" : "hover:bg-hover";
}
