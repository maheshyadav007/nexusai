// Screens visited in this window since it opened: only for browsers without the Navigation API.
let visited = 0;

/** Count one more screen shown in this window. */
export function visit(): void {
  visited += 1;
}

/** Whether going back stays in the app. The browser knows where in its history the window is,
 *  after Back too; a count of visits only goes up, so it's the fallback. */
export function canGoBack(): boolean {
  const navigation = (globalThis as { navigation?: { canGoBack: boolean } }).navigation;
  return navigation ? navigation.canGoBack : visited > 1;
}
