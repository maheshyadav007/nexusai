import { afterEach, describe, expect, it } from "vitest";
import { canGoBack, visit } from "../ui/shell/history";

// Fix (2026-12-07): Back stayed on after going back to the window's first screen, because a
// count of visits only goes up. Where the browser says where it is in history, that decides.
describe("Back", () => {
  afterEach(() => {
    delete (globalThis as { navigation?: unknown }).navigation;
  });

  it("follows the browser's history, after going back too", () => {
    const navigation = { canGoBack: true };
    (globalThis as { navigation?: unknown }).navigation = navigation;
    visit();
    visit();
    visit();
    expect(canGoBack()).toBe(true);
    navigation.canGoBack = false;
    expect(canGoBack()).toBe(false);
  });

  it("falls back to counting screens without the Navigation API", () => {
    visit();
    expect(canGoBack()).toBe(true);
  });
});
