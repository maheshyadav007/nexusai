/** When the put-away sidebar slides in and out. One opening timer and one closing timer, never
 *  more: a second start replaces the first, so leaving always cancels what's pending. */
export function peekTimers(setPeek: (on: boolean) => void, menuOpen: () => boolean, openMs: number, closeMs: number) {
  let opening: ReturnType<typeof setTimeout> | undefined;
  let closing: ReturnType<typeof setTimeout> | undefined;
  const start = () => {
    clearTimeout(opening);
    clearTimeout(closing);
    opening = setTimeout(() => setPeek(true), openMs);
  };
  const cancel = () => clearTimeout(opening);
  const stay = () => clearTimeout(closing);
  const end = () => {
    clearTimeout(opening);
    // A menu opened from the sidebar keeps it in until the menu closes.
    const close = () => {
      if (menuOpen()) closing = setTimeout(close, closeMs);
      else setPeek(false);
    };
    closing = setTimeout(close, closeMs);
  };
  const dispose = () => {
    clearTimeout(opening);
    clearTimeout(closing);
  };
  return { start, cancel, stay, end, dispose };
}
