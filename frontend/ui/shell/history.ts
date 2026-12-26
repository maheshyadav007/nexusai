// Screens visited in this window since it opened, and which one it's on: only for browsers without
// the Navigation API.
let visited: string[] = [];
let at = -1;
// Which way the window is about to step: the button pressed, or 0 when the browser moved by itself.
let going: -1 | 0 | 1 = 0;
let moved = false;

if (typeof window !== "undefined") window.addEventListener("popstate", () => { moved = true; });

type Navigation = { canGoBack: boolean; canGoForward: boolean };
const navigation = () => (globalThis as { navigation?: Navigation }).navigation;

/** Back (-1) or Forward (1) was pressed: the next screen shown is that one, not a new one. */
export function step(way: -1 | 1): void {
  going = way;
  moved = true;
}

/** One more screen shown in this window: a new one, or one it went back or forward to. */
export function visit(path: string): void {
  // Stepped by a key or a swipe, the way is told by which neighbour it landed on.
  const way = going || (visited[at - 1] === path ? -1 : visited[at + 1] === path ? 1 : 0);
  if (moved && way && visited[at + way] === path) at += way;
  else if (path !== visited[at]) {
    visited = [...visited.slice(0, at + 1), path];
    at = visited.length - 1;
  }
  going = 0;
  moved = false;
}

/** Whether going back stays in the app. The browser knows where in its history the window is. */
export function canGoBack(): boolean {
  return navigation()?.canGoBack ?? at > 0;
}

/** Whether there's a screen to go forward to: one the person came back from. */
export function canGoForward(): boolean {
  return navigation()?.canGoForward ?? at < visited.length - 1;
}
