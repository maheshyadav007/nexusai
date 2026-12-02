import { describe, expect, it } from "vitest";
import { focusWhenThere } from "../ui/features/assistant/focusWhenThere";

/** A clock and frames run by hand, so the test needs no browser. */
function frames() {
  let time = 0;
  const queued: (() => void)[] = [];
  return {
    frame: (next: () => void) => queued.push(next),
    now: () => time,
    run(count: number, step = 16) {
      for (let i = 0; i < count && queued.length; i++) {
        time += step;
        (queued.shift() as () => void)();
      }
    },
    get waiting() { return queued.length; },
  };
}

describe("focusWhenThere", () => {
  it("focuses the box once it appears, however many frames that takes", () => {
    const clock = frames();
    let focused = false;
    let there = false;
    focusWhenThere(() => (there ? { focus: () => { focused = true; } } : null), 1000, clock.frame, clock.now);
    clock.run(20);
    expect(focused).toBe(false);
    there = true;
    clock.run(1);
    expect(focused).toBe(true);
    expect(clock.waiting).toBe(0);
  });

  it("stops looking after the time given", () => {
    const clock = frames();
    focusWhenThere(() => null, 100, clock.frame, clock.now);
    clock.run(50);
    expect(clock.waiting).toBe(0);
  });
});
