import { afterEach, describe, expect, it, vi } from "vitest";
import { canGoBack, canGoForward, step, visit } from "../ui/shell/history";

// Fix (2026-12-07): Back stayed on after going back to the window's first screen, because a
// count of visits only goes up. Where the browser says where it is in history, that decides.
describe("Back", () => {
  afterEach(() => {
    delete (globalThis as { navigation?: unknown }).navigation;
  });

  it("follows the browser's history, after going back too", () => {
    const navigation = { canGoBack: true, canGoForward: false };
    (globalThis as { navigation?: unknown }).navigation = navigation;
    visit("/today");
    visit("/matters");
    visit("/planner");
    expect(canGoBack()).toBe(true);
    navigation.canGoBack = false;
    navigation.canGoForward = true;
    expect(canGoBack()).toBe(false);
    expect(canGoForward()).toBe(true);
  });

  it("keeps its own place without the Navigation API, so both arrows are right", () => {
    visit("/today");
    visit("/matters");
    expect([canGoBack(), canGoForward()]).toEqual([true, false]);
    step(-1);
    visit("/today");
    expect(canGoForward()).toBe(true);
    step(1);
    visit("/matters");
    expect(canGoForward()).toBe(false);
    // Somewhere new after going back: nothing is ahead any more.
    step(-1);
    visit("/today");
    visit("/planner");
    expect([canGoBack(), canGoForward()]).toEqual([true, false]);
  });

  it("is off again on the window's first screen", async () => {
    vi.resetModules();
    const fresh = await import("../ui/shell/history");
    fresh.visit("/today");
    fresh.visit("/matters");
    fresh.step(-1);
    fresh.visit("/today");
    expect([fresh.canGoBack(), fresh.canGoForward()]).toEqual([false, true]);
  });
});
