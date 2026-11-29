/** Opening the shield's panel ("For your decision") from elsewhere, such as Today's count: a
 * window event the panel listens for, so neither imports the other. */
const OPEN_WAITING = "nexusai:open-waiting";

export function openWaitingInbox(): void {
  window.dispatchEvent(new Event(OPEN_WAITING));
}

export function onOpenWaitingInbox(run: () => void): () => void {
  window.addEventListener(OPEN_WAITING, run);
  return () => window.removeEventListener(OPEN_WAITING, run);
}
