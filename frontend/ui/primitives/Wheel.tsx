"use client";

import { useEffect, useLayoutEffect, useRef, type ReactNode } from "react";

// The smallest step a mouse wheel's notch makes; a trackpad sends many smaller ones.
const NOTCH = 50;
// How long after the last notch the wheel counts from the chosen row again.
const SETTLED_MS = 400;
// How far a trackpad travels to tick one row, and how long a pause starts the count afresh.
const TRACKPAD_STEP = 36;
const TRACKPAD_PAUSE_MS = 250;
// The drum (2026-11-29, after the spinning counter on transitions.dev; no code copied): each row
// away from the middle turns this far around it and fades this much, and rows past the last
// visible one are hidden. The drum's depth and perspective are in rows.
const DEGREES_PER_ROW = 21;
const FADE_PER_ROW = 0.24;
const ROWS_SHOWN = 4.2;
const DEPTH_IN_ROWS = 2.7;
const PERSPECTIVE_IN_ROWS = 12;
// Each frame the drum closes this share of the gap to the chosen row: a quick, firm settle.
const EASE = 0.28;

/** Which row a mouse wheel's notch moves to, or null to stay. Quick notches count on from where
 * the last one went (`ahead`), before the chosen row has caught up; after a pause, or when
 * `ahead` no longer fits the list, they count from the chosen row. */
export function notchTo({ ahead, chosen, last, since, by }: { ahead: number; chosen: number; last: number; since: number; by: number }): number | null {
  if (last < 0 || chosen < 0 || chosen > last || !by) return null;
  const from = since > SETTLED_MS || ahead < 0 || ahead > last ? chosen : ahead;
  const next = Math.min(Math.max(from + by, 0), last);
  return next === from ? null : next;
}

/** A list that picks by scrolling, like a date picker's drum: the row in the middle band is the
 * chosen one. Each mouse notch, or a short trackpad swipe, ticks one row into the band, and the
 * rows around it turn away and fade. Changing `current` from outside (a click, keys, a decision)
 * rolls that row to the middle. With reduced motion the rows stand flat and move at once. */
export function Wheel<T>({ label, items, keyOf, current, onSettle, children, testid }: {
  label: string;
  items: readonly T[];
  keyOf: (item: T) => string | number;
  /** The index of the chosen row; -1 when none is. */
  current: number;
  /** The row a notch or swipe moved to. */
  onSettle: (index: number) => void;
  children: (item: T, selected: boolean) => ReactNode;
  testid?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const band = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const settle = useRef(onSettle);
  settle.current = onSettle;
  const chosen = useRef(current);
  chosen.current = current;
  // Where the drum is (in rows, may be between two) and where it is going.
  const at = useRef(Math.max(current, 0));
  const goal = useRef(Math.max(current, 0));
  const frame = useRef(0);
  const still = useRef(false);

  const rows = () => Array.from(list.current?.children ?? []) as HTMLElement[];
  const draw = () => {
    const all = rows();
    const height = all[0]?.offsetHeight ?? 0;
    const el = box.current;
    if (!el || !height) return;
    el.style.perspective = `${height * PERSPECTIVE_IN_ROWS}px`;
    if (band.current) {
      band.current.style.height = `${height}px`;
      band.current.style.marginTop = `${-height / 2}px`;
    }
    all.forEach((row, index) => {
      const away = index - at.current;
      const far = Math.abs(away);
      row.style.marginTop = `${-height / 2}px`;
      row.style.transformOrigin = `50% 50% ${-height * DEPTH_IN_ROWS}px`;
      row.style.transform = still.current ? `translateY(${away * height}px)` : `rotateX(${-Math.max(-90, Math.min(90, away * DEGREES_PER_ROW))}deg)`;
      row.style.opacity = far > ROWS_SHOWN ? "0" : String(Math.max(0, 1 - far * FADE_PER_ROW));
      row.style.visibility = far > ROWS_SHOWN ? "hidden" : "visible";
      row.style.zIndex = String(Math.round(100 - far * 10));
    });
  };
  const roll = () => {
    const gap = goal.current - at.current;
    at.current = still.current || Math.abs(gap) < 0.002 ? goal.current : at.current + gap * EASE;
    draw();
    frame.current = at.current === goal.current ? 0 : requestAnimationFrame(roll);
  };
  const go = (index: number) => {
    goal.current = index;
    if (!frame.current) frame.current = requestAnimationFrame(roll);
  };

  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => {
      still.current = reduce.matches;
      draw();
    };
    update();
    reduce.addEventListener("change", update);
    return () => reduce.removeEventListener("change", update);
  }, []);

  // The first time it stands at the chosen row; after that it rolls there.
  const placed = useRef(false);
  useLayoutEffect(() => {
    if (current < 0) return;
    if (!placed.current) {
      at.current = goal.current = current;
      placed.current = true;
      draw();
    } else go(current);
  }, [current]);
  // Rows came or went (a matter done, the list loaded): redraw where it stands.
  useLayoutEffect(() => {
    at.current = Math.min(at.current, Math.max(items.length - 1, 0));
    draw();
  }, [items]);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const watch = new ResizeObserver(() => draw());
    watch.observe(el);
    let ahead = -1;
    let lastNotch = 0;
    let swipe = 0;
    let lastSwipe = 0;
    const step = (by: number, now: number) => {
      const next = notchTo({ ahead, chosen: chosen.current, last: rows().length - 1, since: now - lastNotch, by });
      lastNotch = now;
      if (next === null) return;
      ahead = next;
      settle.current(next);
    };
    const onWheel = (event: WheelEvent) => {
      if (event.ctrlKey) return;
      event.preventDefault();
      const now = performance.now();
      if (event.deltaMode !== 0 || Math.abs(event.deltaY) >= NOTCH) return step(Math.sign(event.deltaY), now);
      swipe = now - lastSwipe > TRACKPAD_PAUSE_MS ? event.deltaY : swipe + event.deltaY;
      lastSwipe = now;
      if (Math.abs(swipe) < TRACKPAD_STEP) return;
      step(Math.sign(swipe), now);
      swipe = 0;
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => {
      watch.disconnect();
      el.removeEventListener("wheel", onWheel);
      cancelAnimationFrame(frame.current);
      frame.current = 0;
    };
  }, []);

  return (
    <div ref={box} aria-label={label} className="relative min-h-wheel flex-1 overflow-hidden">
      <div ref={band} aria-hidden className="absolute inset-x-1 top-1/2 rounded-md bg-surface-raised shadow-raised" />
      <ul ref={list} data-testid={testid} className="relative h-full">
        {items.map((item, index) => (
          <li key={keyOf(item)} className="absolute inset-x-0 top-1/2 backface-hidden">
            {children(item, index === current)}
          </li>
        ))}
      </ul>
    </div>
  );
}
