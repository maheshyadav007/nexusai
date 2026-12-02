/** Focuses an element as soon as it appears, looking once a frame for up to `ms`.
 *
 *  The chat's message box appears a moment after the panel is asked to open, and how long it takes
 *  varies (a slow page, a first open). A fixed 150 ms wait missed it now and then, and then the
 *  double tap opened the chat with nothing focused (review 2026-12-02). */
export function focusWhenThere(
  find: () => { focus: () => void } | null,
  ms = 1000,
  frame: (next: () => void) => void = (next) => window.requestAnimationFrame(next),
  now: () => number = () => performance.now(),
): void {
  const until = now() + ms;
  const look = () => {
    const found = find();
    if (found) found.focus();
    else if (now() < until) frame(look);
  };
  frame(look);
}
