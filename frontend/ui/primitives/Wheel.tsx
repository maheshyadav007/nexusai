"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

// The smallest step a mouse wheel's notch makes; a trackpad sends many smaller ones.
const NOTCH = 50;
// How long after the last notch the wheel counts from the chosen row again.
const SETTLED_MS = 400;

/** Which row a mouse wheel's notch moves to, or null to stay. Quick notches count on from where
 * the last one went (`ahead`), before the chosen row has caught up; after a pause, or when
 * `ahead` no longer fits the list, they count from the chosen row. */
export function notchTo({ ahead, chosen, last, since, by }: { ahead: number; chosen: number; last: number; since: number; by: number }): number | null {
  if (last < 0 || chosen < 0 || chosen > last || !by) return null;
  const from = since > SETTLED_MS || ahead < 0 || ahead > last ? chosen : ahead;
  const next = Math.min(Math.max(from + by, 0), last);
  return next === from ? null : next;
}

/** A list that picks by scrolling, like a date picker: the row resting in the middle is the
 * chosen one, so turning the wheel or flicking the trackpad moves through the rows without a
 * click. Changing `current` from outside (a click, keys, a decision) brings that row to the
 * middle. Rows snap, so the wheel always rests on one. */
export function Wheel<T>({ label, items, keyOf, current, onSettle, children, testid }: {
  label: string;
  items: readonly T[];
  keyOf: (item: T) => string | number;
  /** The index of the chosen row; -1 when none is. */
  current: number;
  /** The row the wheel came to rest on, when it isn't `current`. */
  onSettle: (index: number) => void;
  children: (item: T, selected: boolean) => ReactNode;
  testid?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  // Room above the first row and below the last, so either can rest in the middle.
  const [room, setRoom] = useState(0);
  useLayoutEffect(() => box.current?.style.setProperty("--wheel-room", `${room}px`), [room]);
  const settle = useRef(onSettle);
  settle.current = onSettle;
  const chosen = useRef(current);
  chosen.current = current;

  const rows = () => Array.from(list.current?.children ?? []) as HTMLElement[];
  const middle = () => {
    const el = box.current;
    if (!el) return -1;
    const centre = el.scrollTop + el.clientHeight / 2;
    let best = -1;
    let gap = Infinity;
    rows().forEach((row, index) => {
      const away = Math.abs(row.offsetTop + row.offsetHeight / 2 - centre);
      if (away < gap) [best, gap] = [index, away];
    });
    return best;
  };
  const bring = (index: number, smooth: boolean) => {
    const el = box.current;
    const row = rows()[index];
    if (!el || !row) return;
    el.scrollTo({ top: row.offsetTop + row.offsetHeight / 2 - el.clientHeight / 2, behavior: smooth ? "smooth" : "auto" });
  };

  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => {
      const first = rows()[0];
      setRoom(Math.max(0, Math.round(el.clientHeight / 2 - (first?.offsetHeight ?? 0) / 2)));
    };
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(el);
    return () => watch.disconnect();
  }, [items.length]);

  // The first time, and whenever the chosen row changes from outside, it moves to the middle.
  const placed = useRef(false);
  useLayoutEffect(() => {
    if (current < 0 || !room) return;
    if (middle() !== current || !placed.current) bring(current, placed.current);
    placed.current = true;
  }, [current, room, items.length]);

  // When the wheel stops, the row in the middle is chosen.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const onScroll = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        const at = middle();
        if (at >= 0 && at !== chosen.current) settle.current(at);
      }, 120);
    };
    // A mouse wheel's notch moves exactly one row, like a date picker; a trackpad's small steps
    // scroll freely and snap.
    // Quick notches add up ahead of the chosen row catching up; after a pause they start from
    // the chosen row again, so a notch that came while the list was loading is forgotten.
    let ahead = -1;
    let lastNotch = 0;
    const onWheel = (event: WheelEvent) => {
      const notch = event.deltaMode !== 0 || Math.abs(event.deltaY) >= NOTCH;
      if (!notch || event.ctrlKey) return;
      event.preventDefault();
      const now = performance.now();
      const next = notchTo({ ahead, chosen: chosen.current, last: rows().length - 1, since: now - lastNotch, by: Math.sign(event.deltaY) });
      lastNotch = now;
      if (next === null) return;
      ahead = next;
      settle.current(next);
    };
    el.addEventListener("scroll", onScroll, { passive: true });
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => {
      clearTimeout(timer);
      el.removeEventListener("scroll", onScroll);
      el.removeEventListener("wheel", onWheel);
    };
  }, []);

  return (
    <div ref={box} aria-label={label} className="category-scroll relative min-h-0 flex-1 snap-y snap-mandatory overflow-y-auto overscroll-contain">
      <div aria-hidden className="h-wheel-room shrink-0" />
      <ul ref={list} data-testid={testid} className="flex flex-col">
        {items.map((item, index) => (
          <li key={keyOf(item)} className="snap-center">
            {children(item, index === current)}
          </li>
        ))}
      </ul>
      <div aria-hidden className="h-wheel-room shrink-0" />
    </div>
  );
}
