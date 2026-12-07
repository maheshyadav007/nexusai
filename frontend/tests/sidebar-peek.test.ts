import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { peekTimers } from "../ui/shell/peekTimers";

// Fix (2026-12-07): two starts in a row left the first timer running, so the sidebar slid in
// after the pointer had already left.
describe("the put-away sidebar's peek", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("stays away when the pointer crosses the edge, then the button, then leaves", () => {
    const shown: boolean[] = [];
    const timers = peekTimers((on) => shown.push(on), () => false, 150, 300);
    timers.start();
    vi.advanceTimersByTime(50);
    timers.start();
    vi.advanceTimersByTime(50);
    timers.cancel();
    vi.advanceTimersByTime(1000);
    expect(shown).toEqual([]);
  });

  it("slides in after the pause, and stays while a menu is open", () => {
    const shown: boolean[] = [];
    let menu = true;
    const timers = peekTimers((on) => shown.push(on), () => menu, 150, 300);
    timers.start();
    vi.advanceTimersByTime(150);
    expect(shown).toEqual([true]);
    timers.end();
    vi.advanceTimersByTime(900);
    expect(shown).toEqual([true]);
    menu = false;
    vi.advanceTimersByTime(300);
    expect(shown).toEqual([true, false]);
  });
});
