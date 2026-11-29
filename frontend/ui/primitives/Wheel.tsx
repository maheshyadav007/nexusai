"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

// The smallest step a mouse wheel's notch makes; a trackpad sends many smaller ones.
const NOTCH = 50;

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
    let ahead: number | null = null;
    const onWheel = (event: WheelEvent) => {
      const notch = event.deltaMode !== 0 || Math.abs(event.deltaY) >= NOTCH;
      if (!notch || event.ctrlKey) return;
      event.preventDefault();
      if (ahead === null || ahead === chosen.current) ahead = chosen.current;
      const last = rows().length - 1;
      const next = Math.min(Math.max(ahead + Math.sign(event.deltaY), 0), last);
      if (next === ahead) return;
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
