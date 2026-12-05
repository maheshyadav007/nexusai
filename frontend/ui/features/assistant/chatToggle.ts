// How the chat was shown when the shortcut put it away: in the panel, or as a full page (its address).
export type Shown = { panel: true } | { page: string };

/** What the double tap does next: put the chat away if it's showing, as the panel or a full page,
 *  or bring it back as it was (2026-12-05). `shown` is how it was last put away. */
export function nextChatStep(state: { open: boolean; fullPage: string | null; shown: Shown | null }): { minimise: Shown } | { restore: Shown } {
  if (state.fullPage) return { minimise: { page: state.fullPage } };
  if (state.open) return { minimise: { panel: true } };
  return { restore: state.shown ?? { panel: true } };
}
